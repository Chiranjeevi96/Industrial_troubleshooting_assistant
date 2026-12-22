"""Tests for matching entered fault details against the fault records."""

import pandas as pd
import pytest

from troubleshooter.search import find_matching_faults, missing_inputs, normalize


@pytest.fixture
def records():
    """A small set of fault records: the same error code on two controllers."""
    return pd.DataFrame(
        {
            "manufacturer": ["ABB", "ABB", "FANUC"],
            "equipment_type": ["Industrial Robot", "Industrial Robot", "Industrial Robot"],
            "controller_model": ["IRC5", "OmniCore", "R-30iB"],
            "error_code": ["71058", "71058", "SRVO-062"],
            "fault_title": ["Lost I/O unit (IRC5)", "Lost I/O unit (OmniCore)", "BZAL alarm"],
        }
    )


def test_normalize_ignores_case_and_spaces():
    assert normalize("  Industrial   ROBOT ") == "industrial robot"


def test_finds_exact_match(records):
    results = find_matching_faults(records, "FANUC", "Industrial Robot", "SRVO-062")
    assert results["fault_title"].tolist() == ["BZAL alarm"]


def test_match_ignores_case_and_extra_spaces(records):
    results = find_matching_faults(records, " fanuc ", "industrial  robot", " srvo-062 ")
    assert len(results) == 1


def test_without_controller_model_returns_all_controllers(records):
    results = find_matching_faults(records, "ABB", "Industrial Robot", "71058")
    assert len(results) == 2


def test_controller_model_narrows_results(records):
    results = find_matching_faults(records, "ABB", "Industrial Robot", "71058", "irc5")
    assert results["fault_title"].tolist() == ["Lost I/O unit (IRC5)"]


def test_wrong_controller_model_finds_nothing(records):
    results = find_matching_faults(records, "ABB", "Industrial Robot", "71058", "S4C+")
    assert results.empty


def test_unknown_error_code_finds_nothing(records):
    results = find_matching_faults(records, "ABB", "Industrial Robot", "12345")
    assert results.empty
    assert list(results.columns) == list(records.columns)


def test_missing_inputs_lists_empty_and_blank_fields():
    entered = {"manufacturer": "ABB", "equipment_type": "   ", "error_code": ""}
    assert missing_inputs(entered) == ["equipment_type", "error_code"]


def test_search_refuses_missing_required_input(records):
    with pytest.raises(ValueError, match="error_code"):
        find_matching_faults(records, "ABB", "Industrial Robot", "  ")
