"""Streamlit screen for the industrial troubleshooting assistant.

This file only handles the screen: collecting input and showing results.
All the logic lives in the troubleshooter package.
"""

from pathlib import Path

import pandas as pd
import streamlit as st

from troubleshooter.answers import LLMUnavailable, answer_question
from troubleshooter.formatting import manual_text_to_markdown
from troubleshooter.hybrid_search import load_default_hybrid_search
from troubleshooter.knowledge_base import KnowledgeBaseError, load_fault_records
from troubleshooter.llm_setup import load_llm
from troubleshooter.manual_store import SECTIONS_FILE, load_sections
from troubleshooter.search import (
    find_manual_sections,
    find_matching_faults,
    missing_search_inputs,
    search_by_description,
)

RECORDS_FILE = Path(__file__).parent / "data" / "fault_records.csv"

# A fixed list keeps equipment types consistent with the records file.
EQUIPMENT_TYPES = ["Industrial Robot", "PLC", "Sensor", "Conveyor", "Other machine"]

# Screen labels for the input names used by the search.
FIELD_LABELS = {
    "manufacturer": "Manufacturer",
    "equipment_type": "Equipment type",
    "error_code_or_description": "Error code or fault description",
}

DESCRIPTION_RESULTS = 3

# The most manual sections given to the model for one answer.
ANSWER_SECTIONS = 3


@st.cache_data
def get_records(path):
    """Load the fault records once and reuse them on every rerun."""
    return load_fault_records(path)


@st.cache_data
def get_manual_sections(path):
    """Load the processed manual sections, or None if they have not been built yet."""
    if not path.exists():
        return None
    return load_sections(path)


@st.cache_resource
def get_description_search(path):
    """Load the hybrid search once per app run, or None if the embeddings are not built."""
    events = get_manual_sections(path).query("kind == 'event'").reset_index(drop=True)
    try:
        return load_default_hybrid_search(events)
    except FileNotFoundError:
        return None


def show_manual_section(section, label: str, expanded: bool) -> None:
    """One manual section in a fold-out box, with its full citation."""
    with st.expander(label, expanded=expanded):
        st.caption(
            f"{section.manual_title} ({section.document_id}, "
            f"Rev {section.revision}), page {section.page}"
        )
        st.markdown(manual_text_to_markdown(section.text))


def show_code_results(records, manual_sections, error_code: str, equipment: dict) -> pd.DataFrame:
    """Exact lookup by error code. Returns the manual sections it showed (maybe none)."""
    results = find_matching_faults(records, error_code=error_code, **equipment)
    manual_matches = (
        find_manual_sections(manual_sections, error_code=error_code, **equipment)
        if manual_sections is not None
        else None
    )

    if results.empty and (manual_matches is None or manual_matches.empty):
        st.warning(
            f"No known fault or manual section matches {equipment['manufacturer'].strip()} "
            f"{equipment['equipment_type']}, error code {error_code.strip()}. "
            "Check the code on the controller display."
        )

    if not results.empty:
        st.success(f"{len(results)} matching fault(s) found.")
        for fault in results.itertuples():
            with st.container(border=True):
                st.markdown(f"#### {fault.error_code}: {fault.fault_title}")
                st.markdown(f"**Possible cause:** {fault.possible_cause}")
                st.markdown(f"**What to check:** {fault.diagnostic_check}")
                st.markdown(f"**Recommended action:** {fault.recommended_action}")
                st.caption(
                    f"Source: {fault.source_document}, page {fault.source_page} "
                    f"({fault.manufacturer} {fault.controller_model})"
                )

    if manual_matches is None or manual_matches.empty:
        return pd.DataFrame()
    st.subheader("From the manual")
    for section in manual_matches.itertuples():
        show_manual_section(section, f"{section.error_code}: {section.title}", expanded=True)
    return manual_matches.rename(columns={"error_code": "number"})


def show_description_results(
    description: str, equipment: dict, already_shown: set[str]
) -> pd.DataFrame:
    """Search the manual by meaning and keywords, leaving out sections already shown.

    Returns the sections it showed (maybe none).
    """
    with st.spinner("Searching the manual (the first search loads the model)..."):
        description_search = get_description_search(SECTIONS_FILE)
    if description_search is None:
        st.info(
            "Search by description needs the embeddings. Build them with: "
            "python -m troubleshooter.vector_search"
        )
        return pd.DataFrame()

    matches = search_by_description(
        description_search, description, k=DESCRIPTION_RESULTS, **equipment
    )
    matches = matches[~matches["section_id"].isin(already_shown)]
    if matches.empty:
        st.warning(
            f"No manual sections found for {equipment['manufacturer'].strip()} "
            f"{equipment['equipment_type']} from your description."
        )
        return pd.DataFrame()

    st.subheader("Closest matches for your description")
    st.caption(
        "Found by meaning and keywords. Compare each description with what you "
        "see on the machine before acting on it."
    )
    for rank, section in enumerate(matches.itertuples(), start=1):
        show_manual_section(section, f"{rank}. {section.number}: {section.title}", rank == 1)
    return matches


def source_line(number: int, section) -> str:
    """One source of the answer, with the page from our own data."""
    return (
        f"- [{number}] {section.number}: {section.title}, page {section.page} "
        f"({section.document_id} Rev {section.revision})"
    )


def show_ai_answer(sections: pd.DataFrame, description: str, error_code: str,
                   allow_online: bool) -> None:
    """A short answer written only from these sections, or a plain note why there is none."""
    st.subheader("AI answer")
    llm = load_llm(allow_online)
    if llm is None:
        if allow_online:
            st.info(
                "No AI answer: there is no GEMINI_API_KEY in the .env file "
                "(see .env.example). The manual sections below are complete."
            )
        else:
            st.info("Online AI is off, so there is no AI answer. "
                    "The manual sections below are complete.")
        return

    try:
        with st.spinner("Writing an answer from the manual sections..."):
            answer = answer_question(llm, sections, description, error_code)
    except LLMUnavailable as error:
        st.warning(f"No AI answer: {error} The manual sections below are complete.")
        return
    if not answer.found:
        st.info(
            "The manual sections found do not describe this problem, so there is no AI answer. "
            "Compare the sections below with the machine, or describe the fault in other words."
        )
        return
    if not answer.checked:
        st.warning(
            "The AI answer could not be checked against the manual sections, so it is not "
            "shown. Use the manual sections below."
        )
        return

    with st.container(border=True):
        st.markdown(answer.text)
        sources = [source_line(n, sections.iloc[n - 1]) for n in answer.cited]
        st.markdown("**Sources**\n\n" + "\n".join(sources))
        st.caption(
            f"Written by {answer.model} from the manual sections below. Check each step "
            "against the manual and follow site safety procedures before acting."
        )


st.set_page_config(page_title="Industrial Troubleshooting Assistant", layout="wide")
st.title("Industrial Troubleshooting Assistant")
st.caption(
    "Suggests possible causes and checks from a knowledge base of known faults. "
    "Always verify against the manufacturer's documentation and follow site "
    "safety procedures before working on equipment."
)

try:
    records = get_records(RECORDS_FILE)
except KnowledgeBaseError as error:
    st.error(f"The fault records file has a problem: {error}")
    st.stop()

manual_sections = get_manual_sections(SECTIONS_FILE)

with st.form("fault_form"):
    st.subheader("Equipment")
    col1, col2, col3 = st.columns(3)
    manufacturer = col1.text_input("Manufacturer", placeholder="e.g. ABB")
    equipment_type = col2.selectbox(
        "Equipment type", EQUIPMENT_TYPES, index=None, placeholder="Choose a type"
    )
    controller_model = col3.text_input("Controller model (optional)", placeholder="e.g. IRC5")

    st.subheader("Fault")
    st.caption("Enter the error code if the controller shows one, a description, or both.")
    col1, col2 = st.columns([1, 2])
    error_code = col1.text_input("Error code", placeholder="e.g. 71058")
    operating_conditions = col2.text_input(
        "Operating conditions (optional)", placeholder="e.g. automatic mode, mid-cycle"
    )
    fault_description = st.text_area(
        "Fault description", placeholder="What happened, in your own words"
    )
    allow_online = st.toggle(
        "Online AI answer",
        value=True,
        help="Sends the fault description and the matching manual sections to Google Gemini. "
        "Turn this off at sites that do not allow fault details to leave the site.",
    )

    submitted = st.form_submit_button("Find possible causes", type="primary")

if submitted:
    entered = {
        "manufacturer": manufacturer,
        "equipment_type": equipment_type or "",
        "error_code": error_code,
        "fault_description": fault_description,
    }
    equipment = {
        "manufacturer": manufacturer,
        "equipment_type": equipment_type or "",
        "controller_model": controller_model,
    }
    missing = missing_search_inputs(entered)
    if missing:
        names = ", ".join(FIELD_LABELS[name] for name in missing)
        st.error(f"Please fill in: {names}")
    else:
        # Kept empty for now and filled last, so the answer appears above the results
        # it is written from.
        answer_area = st.container()

        code_sections = pd.DataFrame()
        if error_code.strip():
            code_sections = show_code_results(records, manual_sections, error_code, equipment)
        description_sections = pd.DataFrame()
        if fault_description.strip() and manual_sections is not None:
            already_shown = set(code_sections.get("section_id", []))
            description_sections = show_description_results(
                fault_description, equipment, already_shown
            )

        # An error code already leads to the exact section, so the AI answer is only
        # written for a description in the engineer's own words.
        shown_sections = pd.concat([code_sections, description_sections], ignore_index=True)
        if fault_description.strip() and not shown_sections.empty:
            with answer_area:
                show_ai_answer(
                    shown_sections.head(ANSWER_SECTIONS), fault_description, error_code,
                    allow_online,
                )

        if manual_sections is None:
            st.info(
                "Manual text is not available yet. Download the manual into data/manuals/ "
                "and run: python -m troubleshooter.manual_store"
            )

        with st.expander("Details entered"):
            st.write(f"**Operating conditions:** {operating_conditions.strip() or 'Not given'}")
            st.write(f"**Fault description:** {fault_description.strip() or 'Not given'}")

with st.expander(f"Knowledge base ({len(records)} faults)"):
    st.dataframe(records, hide_index=True, width="stretch")
