"""Find the known faults that match what the engineer entered."""

import pandas as pd

# Inputs the error code search cannot work without.
REQUIRED_INPUTS = ("manufacturer", "equipment_type", "error_code")


def normalize(text: str) -> str:
    """Return text in a form that ignores capital letters and extra spaces.

    "  Industrial   ROBOT " and "industrial robot" both become "industrial robot".
    """
    return " ".join(text.split()).casefold()


def missing_inputs(entered: dict[str, str]) -> list[str]:
    """Return the names of required inputs that are empty or only spaces."""
    return [name for name in REQUIRED_INPUTS if not entered.get(name, "").strip()]


def missing_search_inputs(entered: dict[str, str]) -> list[str]:
    """What is missing before any search can run.

    The equipment must always be given, plus an error code, a fault
    description, or both. The last two count as one requirement, named
    "error_code_or_description".
    """
    missing = [name for name in ("manufacturer", "equipment_type") if not entered.get(name, "").strip()]
    if not entered.get("error_code", "").strip() and not entered.get("fault_description", "").strip():
        missing.append("error_code_or_description")
    return missing


def matches_equipment(
    rows: pd.DataFrame, manufacturer: str, equipment_type: str, controller_model: str = ""
) -> pd.Series:
    """True for each row that belongs to the entered equipment.

    Manufacturer and equipment type must match. A controller model, when
    given, must match too. Capital letters and extra spaces are ignored.
    """
    is_match = (rows["manufacturer"].map(normalize) == normalize(manufacturer)) & (
        rows["equipment_type"].map(normalize) == normalize(equipment_type)
    )
    if controller_model.strip():
        is_match &= rows["controller_model"].map(normalize) == normalize(controller_model)
    return is_match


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

    is_match = matches_equipment(records, manufacturer, equipment_type, controller_model) & (
        records["error_code"].map(normalize) == normalize(error_code)
    )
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


def search_by_description(
    search,
    description: str,
    manufacturer: str,
    equipment_type: str,
    controller_model: str = "",
    k: int = 3,
    candidates: int = 20,
) -> pd.DataFrame:
    """Return the k best sections for a fault description, for the entered equipment only.

    search is any object with a search(text, k) method, such as HybridSearch.
    It is asked for more candidates than needed, because results for other
    equipment are removed afterwards.
    """
    found = search.search(description, k=candidates)
    keep = matches_equipment(found, manufacturer, equipment_type, controller_model)
    return found[keep].head(k).reset_index(drop=True)
