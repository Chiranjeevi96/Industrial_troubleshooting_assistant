"""Load the fault records file and check that it is usable."""

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = [
    "manufacturer",
    "equipment_type",
    "controller_model",
    "error_code",
    "fault_title",
    "possible_cause",
    "diagnostic_check",
    "recommended_action",
    "source_document",
    "source_page",
]

# Every record needs a value in these columns. controller_model is left out
# because some equipment (a sensor, a conveyor) has no controller model.
MUST_HAVE_VALUE = [col for col in REQUIRED_COLUMNS if col != "controller_model"]


class KnowledgeBaseError(ValueError):
    """Raised when the fault records file is missing columns or values."""


def load_fault_records(csv_path: str | Path) -> pd.DataFrame:
    """Read the fault records CSV, check it and return a clean DataFrame.

    Every value is read as text and stripped of leading and trailing spaces.
    Raises KnowledgeBaseError if a required column is missing or a
    must-have value is empty.
    """
    records = pd.read_csv(csv_path, dtype=str, keep_default_na=False)

    missing_columns = [col for col in REQUIRED_COLUMNS if col not in records.columns]
    if missing_columns:
        raise KnowledgeBaseError(f"Missing column(s): {', '.join(missing_columns)}")

    records = records[REQUIRED_COLUMNS].apply(lambda column: column.str.strip())

    for col in MUST_HAVE_VALUE:
        empty_rows = records.index[records[col] == ""].tolist()
        if empty_rows:
            # +2 turns a row index into a line number: 1 for the header line,
            # 1 because file lines are counted from 1, not 0.
            line_numbers = [row + 2 for row in empty_rows]
            raise KnowledgeBaseError(f"Empty '{col}' on line(s) {line_numbers} of {csv_path}")

    return records
