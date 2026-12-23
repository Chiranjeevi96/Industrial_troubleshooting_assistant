"""Streamlit screen for the industrial troubleshooting assistant.

This file only handles the screen: collecting input and showing results.
All the logic lives in the troubleshooter package.
"""

from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from troubleshooter import report_history
from troubleshooter.answers import Answer, LLMUnavailable, answer_question
from troubleshooter.formatting import manual_text_to_markdown
from troubleshooter.hybrid_search import load_default_hybrid_search
from troubleshooter.knowledge_base import KnowledgeBaseError, load_fault_records
from troubleshooter.llm_setup import load_llm
from troubleshooter.maintenance_report import (
    RESULTS,
    MaintenanceReport,
    ManualSource,
    report_problems,
)
from troubleshooter.manual_store import SECTIONS_FILE, load_sections
from troubleshooter.report_pdf import report_pdf
from troubleshooter.search import (
    find_manual_sections,
    find_matching_faults,
    missing_search_inputs,
    normalize,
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

# The most earlier reports shown for one fault.
HISTORY_RESULTS = 5

# The report fields that describe one repair. A new search clears them, so the last
# repair's text (or robot) is never carried into the next report by mistake.
REPAIR_FIELDS = ("asset_id", "root_cause", "actions_taken", "parts_replaced", "downtime",
                 "result", "follow_up", "sources_used")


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


def get_answer(llm, sections: pd.DataFrame, description: str, error_code: str) -> Answer | str:
    """The model's answer, or why there is none.

    Kept for the rest of the session, so redrawing the screen (for example to save a report)
    does not ask the model again. A new search clears it.
    """
    answers = st.session_state.setdefault("answers", {})
    key = (description, error_code, tuple(sections["section_id"]))
    if key not in answers:
        try:
            with st.spinner("Writing an answer from the manual sections..."):
                answers[key] = answer_question(llm, sections, description, error_code)
        except LLMUnavailable as error:
            answers[key] = str(error)
    return answers[key]


def show_ai_answer(sections: pd.DataFrame, description: str, error_code: str,
                   allow_online: bool) -> list[str]:
    """A short answer written only from these sections, or a plain note why there is none.

    Returns the numbers of the sections the shown answer cited (none when no answer is shown).
    """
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
        return []

    answer = get_answer(llm, sections, description, error_code)
    if isinstance(answer, str):
        st.warning(f"No AI answer: {answer} The manual sections below are complete.")
        return []
    if not answer.found:
        st.info(
            "The manual sections found do not describe this problem, so there is no AI answer. "
            "Compare the sections below with the machine, or describe the fault in other words."
        )
        return []
    if not answer.checked:
        st.warning(
            "The AI answer could not be checked against the manual sections, so it is not "
            "shown. Use the manual sections below."
        )
        return []

    with st.container(border=True):
        st.markdown(answer.text)
        sources = [source_line(n, sections.iloc[n - 1]) for n in answer.cited]
        st.markdown("**Sources**\n\n" + "\n".join(sources))
        st.caption(
            f"Written by {answer.model} from the manual sections below. Check each step "
            "against the manual and follow site safety procedures before acting."
        )
    return [sections.iloc[n - 1]["number"] for n in answer.cited]


def show_text_field(label: str, text: str) -> None:
    """A label and text that may run over several lines."""
    st.markdown(f"**{label}:**")
    st.text(text)


def show_history(equipment: dict, codes: set[str]) -> None:
    """Earlier reports saved on this machine for the same equipment and fault."""
    reports, unreadable = report_history.load_reports(report_history.HISTORY_FILE)
    if unreadable:
        st.warning(f"{unreadable} saved report(s) could not be read and were skipped.")
    related = report_history.related_reports(
        reports, equipment["manufacturer"], equipment["equipment_type"], codes
    )
    # The report saved for this search is shown in the report section, not as an earlier one.
    saved = st.session_state.get("saved_report")
    if saved is not None:
        related = [report for report in related if report.report_id != saved.report_id]
    if not related:
        return

    st.subheader("Earlier reports for this fault")
    st.caption(f"{len(related)} report(s) saved on this machine, newest first.")
    for position, report in enumerate(related[:HISTORY_RESULTS]):
        label = f"{report.reported_at:%d %b %Y}: {report.asset_id} ({report.result})"
        with st.expander(label, expanded=position == 0):
            show_text_field("Root cause found", report.root_cause)
            show_text_field("Actions taken", report.actions_taken)
            if report.parts_replaced:
                show_text_field("Parts replaced", report.parts_replaced)
            if report.follow_up:
                show_text_field("Follow-up needed", report.follow_up)
            st.caption(f"{report.report_id} by {report.engineer}, "
                       f"downtime {report.downtime_minutes} minutes")
            st.download_button(
                "Download PDF", report_pdf(report), file_name=f"{report.report_id}.pdf",
                mime="application/pdf", key=f"history_pdf_{position}", on_click="ignore",
            )


def section_label(section) -> str:
    return f"{section.number}: {section.title}"


def likely_sections_used(sections: pd.DataFrame, cited: list[str], error_code: str) -> list[str]:
    """Labels of the sections most likely used for the repair, to pre-select in the report.

    The ones the AI answer cited; otherwise the error code's own section; otherwise the
    closest match. The engineer confirms or changes the choice.
    """
    if sections.empty:
        return []
    if cited:
        chosen = sections[sections["number"].isin(cited)]
    else:
        chosen = sections[sections["number"].map(normalize) == normalize(error_code)]
        if chosen.empty:
            chosen = sections.head(1)
    return [section_label(section) for section in chosen.itertuples()]


def manual_sources(sections: pd.DataFrame, labels: list[str]) -> list[ManualSource]:
    """The chosen manual sections, as sources for a report."""
    return [
        ManualSource(section.number, section.title, section.page,
                     f"{section.document_id} Rev {section.revision}")
        for section in sections.itertuples()
        if section_label(section) in labels
    ]


def show_report_form(search: dict, sections: pd.DataFrame, cited: list[str]) -> None:
    """The maintenance report: what was found and done, saved and offered as a PDF."""
    st.subheader("Maintenance report")
    saved = st.session_state.get("saved_report")
    if saved is not None:
        st.success(f"Report {saved.report_id} saved on this machine.")
        st.download_button(
            "Download the report as PDF", report_pdf(saved), file_name=f"{saved.report_id}.pdf",
            mime="application/pdf", type="primary", key="saved_report_pdf", on_click="ignore",
        )
        st.caption("To record another repair, run a new search.")
        return

    st.caption(
        "After the repair, record what you found and did. The equipment, fault and manual "
        "sections above are added for you."
    )
    with st.form("report_form"):
        col1, col2 = st.columns(2)
        # Streamlit forgets a widget's value once it is no longer drawn (the form is hidden
        # after saving), so the last engineer's name is remembered separately.
        engineer = col1.text_input(
            "Engineer name", value=st.session_state.get("last_engineer", ""), key="engineer"
        )
        asset_id = col2.text_input(
            "Site, line and robot ID", placeholder="e.g. Plant 1 / Line 3 / R-12", key="asset_id"
        )
        root_cause = st.text_area("Root cause found", key="root_cause")
        actions_taken = st.text_area("Actions taken", key="actions_taken")
        parts_replaced = st.text_area(
            "Parts replaced (optional, one per line)", placeholder="e.g. 3HAC12345-1 x 1",
            key="parts_replaced",
        )
        col1, col2 = st.columns(2)
        downtime = col1.number_input("Downtime (minutes)", min_value=0, step=5, key="downtime")
        result = col2.selectbox("Result", RESULTS, key="result")
        follow_up = st.text_area("Follow-up needed (required unless Fixed)", key="follow_up")
        sources_used = st.multiselect(
            "Manual sections used",
            [section_label(section) for section in sections.itertuples()],
            default=likely_sections_used(sections, cited, search["error_code"]),
            help="Pre-selected from the AI answer or the error code. Remove any that did not "
            "apply: earlier reports are matched by these sections.",
            key="sources_used",
        )
        save = st.form_submit_button("Save report", key="save_report")
    if not save:
        return

    report = MaintenanceReport(
        reported_at=datetime.now().astimezone(),
        manufacturer=search["manufacturer"],
        equipment_type=search["equipment_type"],
        controller_model=search["controller_model"],
        error_code=search["error_code"].strip(),
        fault_description=search["fault_description"].strip(),
        engineer=engineer.strip(),
        asset_id=asset_id.strip(),
        root_cause=root_cause.strip(),
        actions_taken=actions_taken.strip(),
        result=result,
        downtime_minutes=int(downtime),
        parts_replaced=parts_replaced.strip(),
        follow_up=follow_up.strip(),
        sources=manual_sources(sections, sources_used),
        ai_answer_shown=bool(cited),
    )
    problems = report_problems(report)
    if problems:
        st.error("The report is not complete:\n\n" + "\n".join(f"- {p}" for p in problems))
        return
    report_history.save_report(report, report_history.HISTORY_FILE)
    st.session_state["last_engineer"] = report.engineer
    # Saved once per search: redrawing shows the download instead of the form, so the
    # same repair cannot be saved twice by pressing the button again.
    st.session_state["saved_report"] = report
    st.rerun()


def show_search_results(search: dict) -> tuple[pd.DataFrame, list[str]]:
    """Everything found for the search. Returns the manual sections shown and the ones the
    AI answer cited, for the maintenance report."""
    equipment = {
        name: search[name] for name in ("manufacturer", "equipment_type", "controller_model")
    }
    error_code = search["error_code"]
    fault_description = search["fault_description"]

    # Kept empty for now and filled last, so the answer and the site's history appear
    # above the results they come from.
    answer_area = st.container()
    history_area = st.container()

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
    cited = []
    if fault_description.strip() and not shown_sections.empty:
        with answer_area:
            cited = show_ai_answer(
                shown_sections.head(ANSWER_SECTIONS), fault_description, error_code,
                search["allow_online"],
            )

    with history_area:
        codes = {error_code, *shown_sections.get("number", [])}
        show_history(equipment, codes)

    if manual_sections is None:
        st.info(
            "Manual text is not available yet. Download the manual into data/manuals/ "
            "and run: python -m troubleshooter.manual_store"
        )

    with st.expander("Details entered"):
        st.write(f"**Operating conditions:** {search['operating_conditions'] or 'Not given'}")
        st.write(f"**Fault description:** {fault_description.strip() or 'Not given'}")
    return shown_sections, cited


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
    missing = missing_search_inputs(entered)
    if missing:
        st.session_state.pop("search", None)
        names = ", ".join(FIELD_LABELS[name] for name in missing)
        st.error(f"Please fill in: {names}")
    else:
        # The search is kept in the session, so the results stay on screen while the
        # engineer fills in the report below them (every button press redraws the page).
        st.session_state["search"] = {
            **entered,
            "controller_model": controller_model,
            "operating_conditions": operating_conditions.strip(),
            "allow_online": allow_online,
        }
        st.session_state["answers"] = {}
        st.session_state.pop("saved_report", None)
        for field_name in REPAIR_FIELDS:
            st.session_state.pop(field_name, None)

search = st.session_state.get("search")
if search is not None:
    shown_sections, cited = show_search_results(search)
    show_report_form(search, shown_sections, cited)

with st.expander(f"Knowledge base ({len(records)} faults)"):
    st.dataframe(records, hide_index=True, width="stretch")
