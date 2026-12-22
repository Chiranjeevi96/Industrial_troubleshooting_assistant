"""Streamlit screen for the industrial troubleshooting assistant.

This file only handles the screen: collecting input and showing results.
All the logic lives in the troubleshooter package.
"""

from pathlib import Path

import streamlit as st

from troubleshooter.knowledge_base import KnowledgeBaseError, load_fault_records
from troubleshooter.search import find_matching_faults, missing_inputs

RECORDS_FILE = Path(__file__).parent / "data" / "fault_records.csv"

# A fixed list keeps equipment types consistent with the records file.
EQUIPMENT_TYPES = ["Industrial Robot", "PLC", "Sensor", "Conveyor", "Other machine"]

# Screen labels for the input names used by the search.
FIELD_LABELS = {
    "manufacturer": "Manufacturer",
    "equipment_type": "Equipment type",
    "error_code": "Error code",
}


@st.cache_data
def get_records(path):
    """Load the fault records once and reuse them on every rerun."""
    return load_fault_records(path)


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

with st.form("fault_form"):
    st.subheader("Equipment")
    col1, col2, col3 = st.columns(3)
    manufacturer = col1.text_input("Manufacturer", placeholder="e.g. ABB")
    equipment_type = col2.selectbox(
        "Equipment type", EQUIPMENT_TYPES, index=None, placeholder="Choose a type"
    )
    controller_model = col3.text_input("Controller model (optional)", placeholder="e.g. IRC5")

    st.subheader("Fault")
    col1, col2 = st.columns([1, 2])
    error_code = col1.text_input("Error code", placeholder="e.g. 71058")
    operating_conditions = col2.text_input(
        "Operating conditions (optional)", placeholder="e.g. automatic mode, mid-cycle"
    )
    fault_description = st.text_area(
        "Fault description (optional)", placeholder="What happened, in your own words"
    )

    submitted = st.form_submit_button("Find possible causes", type="primary")

if submitted:
    entered = {
        "manufacturer": manufacturer,
        "equipment_type": equipment_type or "",
        "error_code": error_code,
    }
    missing = missing_inputs(entered)
    if missing:
        names = ", ".join(FIELD_LABELS[name] for name in missing)
        st.error(f"Please fill in: {names}")
    else:
        results = find_matching_faults(records, controller_model=controller_model, **entered)
        if results.empty:
            st.warning(
                f"No known fault matches {manufacturer.strip()} {equipment_type}, "
                f"error code {error_code.strip()}. Check the code on the controller "
                f"display. The knowledge base currently holds {len(records)} faults."
            )
        else:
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

        with st.expander("Details entered"):
            st.write(f"**Operating conditions:** {operating_conditions.strip() or 'Not given'}")
            st.write(f"**Fault description:** {fault_description.strip() or 'Not given'}")

with st.expander(f"Knowledge base ({len(records)} faults)"):
    st.dataframe(records, hide_index=True, width="stretch")
