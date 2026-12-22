"""Find the known faults that match what the engineer entered."""

import pandas as pd

# Inputs the search cannot work without.
REQUIRED_INPUTS = ("manufacturer", "equipment_type", "error_code")


def normalize(text: str) -> str:
    """Return text in a form that ignores capital letters and extra spaces.

    "  Industrial   ROBOT " and "industrial robot" both become "industrial robot".
    """
    return " ".join(text.split()).casefold()


def missing_inputs(entered: dict[str, str]) -> list[str]:
    """Return the names of required inputs that are empty or only spaces."""
    return [name for name in REQUIRED_INPUTS if not entered.get(name, "").strip()]


def find_matching_faults(
    records: pd.DataFrame,
    manufacturer: str,
    equipment_type: str,
    error_code: str,
    controller_model: str = "",
) -> pd.DataFrame:
    """Return the fault records that match the entered details.

    Manufacturer, equipment type and error code must all match. A controller
    model, when given, narrows the results further. Matching ignores capital
    letters and extra spaces. Returns an empty DataFrame when nothing matches.
    Raises ValueError if a required input is empty.
    """
    entered = {
        "manufacturer": manufacturer,
        "equipment_type": equipment_type,
        "error_code": error_code,
    }
    missing = missing_inputs(entered)
    if missing:
        raise ValueError(f"Cannot search without: {', '.join(missing)}")

    is_match = (
        (records["manufacturer"].map(normalize) == normalize(manufacturer))
        & (records["equipment_type"].map(normalize) == normalize(equipment_type))
        & (records["error_code"].map(normalize) == normalize(error_code))
    )
    if controller_model.strip():
        is_match &= records["controller_model"].map(normalize) == normalize(controller_model)

    return records[is_match].reset_index(drop=True)



def find_manual_sections(
    sections: pd.DataFrame,
    manufacturer: str,
    equipment_type: str,
    error_code: str,
    controller_model: str = "",
) -> pd.DataFrame:
    """Return the manual's event sections for the entered error code.

    Uses exactly the same matching rules as find_matching_faults, by treating
    each event section's number as its error code.
    """
    events = sections[sections["kind"] == "event"].rename(columns={"number": "error_code"})
    return find_matching_faults(events, manufacturer, equipment_type, error_code, controller_model)
