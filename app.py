"""Streamlit screen for the industrial troubleshooting assistant.

This file only handles the screen: collecting input and showing results.
All the logic lives in the troubleshooter package.
"""

from pathlib import Path

import streamlit as st

from troubleshooter.formatting import manual_text_to_markdown
from troubleshooter.hybrid_search import load_default_hybrid_search
from troubleshooter.knowledge_base import KnowledgeBaseError, load_fault_records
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


def show_code_results(records, manual_sections, error_code: str, equipment: dict) -> set[str]:
    """Exact lookup by error code. Returns the ids of the manual sections it showed."""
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
        return set()
    st.subheader("From the manual")
    for section in manual_matches.itertuples():
        show_manual_section(section, f"{section.error_code}: {section.title}", expanded=True)
    return set(manual_matches["section_id"])


def show_description_results(description: str, equipment: dict, already_shown: set[str]) -> None:
    """Search the manual by meaning and keywords, leaving out sections already shown."""
    with st.spinner("Searching the manual (the first search loads the model)..."):
        description_search = get_description_search(SECTIONS_FILE)
    if description_search is None:
        st.info(
            "Search by description needs the embeddings. Build them with: "
            "python -m troubleshooter.vector_search"
        )
        return

    matches = search_by_description(
        description_search, description, k=DESCRIPTION_RESULTS, **equipment
    )
    matches = matches[~matches["section_id"].isin(already_shown)]
    if matches.empty:
        st.warning(
            f"No manual sections found for {equipment['manufacturer'].strip()} "
            f"{equipment['equipment_type']} from your description."
        )
        return

    st.subheader("Closest matches for your description")
    st.caption(
        "Found by meaning and keywords. Compare each description with what you "
        "see on the machine before acting on it."
    )
    for rank, section in enumerate(matches.itertuples(), start=1):
        show_manual_section(section, f"{rank}. {section.number}: {section.title}", rank == 1)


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
        shown = set()
        if error_code.strip():
            shown = show_code_results(records, manual_sections, error_code, equipment)
        if fault_description.strip() and manual_sections is not None:
            show_description_results(fault_description, equipment, shown)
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
