"""Tests for loading and checking the fault records file."""

from pathlib import Path

import pytest

from troubleshooter.knowledge_base import (
    REQUIRED_COLUMNS,
    KnowledgeBaseError,
    load_fault_records,
)

REAL_RECORDS_FILE = Path(__file__).parent.parent / "data" / "fault_records.csv"

HEADER = ",".join(REQUIRED_COLUMNS)
GOOD_ROW = "ABB,Industrial Robot,IRC5,71058,Lost communication,Cause,Check,Action,Doc,315"


def write_csv(folder, *lines):
    """Write the given lines to a CSV file in a temporary folder and return its path."""
    csv_file = folder / "records.csv"
    csv_file.write_text("\n".join(lines), encoding="utf-8")
    return csv_file


def test_real_records_file_loads():
    records = load_fault_records(REAL_RECORDS_FILE)
    assert not records.empty
    assert list(records.columns) == REQUIRED_COLUMNS


def test_error_code_stays_text(tmp_path):
    csv_file = write_csv(tmp_path, HEADER, GOOD_ROW.replace("71058", "00715"))
    records = load_fault_records(csv_file)
    assert records.loc[0, "error_code"] == "00715"


def test_extra_spaces_are_removed(tmp_path):
    csv_file = write_csv(tmp_path, HEADER, GOOD_ROW.replace("ABB", "  ABB  "))
    records = load_fault_records(csv_file)
    assert records.loc[0, "manufacturer"] == "ABB"


def test_missing_column_is_reported(tmp_path):
    header_without_page = HEADER.replace(",source_page", "")
    row_without_page = GOOD_ROW.rsplit(",", 1)[0]
    csv_file = write_csv(tmp_path, header_without_page, row_without_page)
    with pytest.raises(KnowledgeBaseError, match="source_page"):
        load_fault_records(csv_file)


def test_empty_required_value_is_reported(tmp_path):
    csv_file = write_csv(tmp_path, HEADER, GOOD_ROW.replace("Cause", ""))
    with pytest.raises(KnowledgeBaseError, match="possible_cause"):
        load_fault_records(csv_file)


def test_controller_model_may_be_empty(tmp_path):
    csv_file = write_csv(tmp_path, HEADER, GOOD_ROW.replace("IRC5", ""))
    records = load_fault_records(csv_file)
    assert records.loc[0, "controller_model"] == ""
