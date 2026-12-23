"""Tests for the maintenance report and its checks."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from troubleshooter.maintenance_report import (
    MaintenanceReport,
    ManualSource,
    report_problems,
)

INDIA_TIME = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def report():
    """A complete report, as an engineer would fill it in after fixing a fault."""
    return MaintenanceReport(
        reported_at=datetime(2026, 12, 23, 14, 15, 2, tzinfo=INDIA_TIME),
        manufacturer="ABB",
        equipment_type="Industrial Robot",
        controller_model="IRC5",
        error_code="37206",
        fault_description="Pendant went dark and the system halted",
        engineer="A. Engineer",
        asset_id="Plant 1 / Line 3 / R-12",
        root_cause="Loose 12V supply connector to the teach pendant",
        actions_taken="Reseated and secured the connector, tested the pendant",
        result="Fixed",
        downtime_minutes=35,
        sources=[ManualSource("37206", "Power fault: 12V TPU supply", "164",
                              "3HAC020738-001 Rev K")],
        ai_answer_shown=True,
    )


def test_a_complete_report_has_no_problems(report):
    assert report_problems(report) == []


def test_report_id_comes_from_the_date_and_time(report):
    assert report.report_id == "MR-20261223-141502"


def test_missing_engineer_fields_are_listed_by_their_screen_labels(report):
    incomplete = replace(report, engineer=" ", root_cause="")
    assert report_problems(incomplete) == [
        "Engineer name is missing.",
        "Root cause found is missing.",
    ]


def test_follow_up_is_required_unless_the_fault_is_fixed(report):
    escalated = replace(report, result="Escalated")
    assert report_problems(escalated) == [
        "Follow-up needed is required when the result is not Fixed."
    ]
    assert report_problems(replace(escalated, follow_up="Order a new pendant cable")) == []


def test_unknown_result_is_refused(report):
    assert "Result must be one of" in report_problems(replace(report, result="Done"))[0]


def test_negative_downtime_is_refused(report):
    assert report_problems(replace(report, downtime_minutes=-5)) == [
        "Downtime must be 0 minutes or more."
    ]


def test_a_code_or_a_description_is_needed(report):
    no_fault = replace(report, error_code="", fault_description=" ")
    assert report_problems(no_fault) == ["Error code or fault description is missing."]
