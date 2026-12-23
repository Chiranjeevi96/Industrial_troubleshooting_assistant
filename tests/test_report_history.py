"""Tests for saving maintenance reports and finding earlier ones for a fault."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from troubleshooter.maintenance_report import MaintenanceReport, ManualSource
from troubleshooter.report_history import load_reports, related_reports, save_report

INDIA_TIME = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def report():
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
        actions_taken="Reseated and secured the connector",
        result="Fixed",
        downtime_minutes=35,
        parts_replaced="Cable tie x 4",
        sources=[ManualSource("37206", "Power fault: 12V TPU supply", "164",
                              "3HAC020738-001 Rev K")],
        ai_answer_shown=True,
    )


def test_a_saved_report_comes_back_unchanged(report, tmp_path):
    history = tmp_path / "reports" / "history.jsonl"
    save_report(report, history)
    reports, unreadable = load_reports(history)
    assert reports == [report]
    assert reports[0].reported_at.utcoffset() == timedelta(hours=5, minutes=30)
    assert unreadable == 0


def test_each_report_is_added_to_the_end(report, tmp_path):
    history = tmp_path / "history.jsonl"
    save_report(report, history)
    save_report(replace(report, error_code="71058"), history)
    reports, _ = load_reports(history)
    assert [r.error_code for r in reports] == ["37206", "71058"]


def test_no_history_file_means_no_reports(tmp_path):
    assert load_reports(tmp_path / "missing.jsonl") == ([], 0)


def test_a_damaged_line_is_skipped_and_counted(report, tmp_path):
    history = tmp_path / "history.jsonl"
    save_report(report, history)
    with history.open("a", encoding="utf-8") as file:
        file.write('{"this line": "was cut short\n')
    save_report(report, history)
    reports, unreadable = load_reports(history)
    assert len(reports) == 2
    assert unreadable == 1


def test_related_reports_match_by_code_or_manual_section_newest_first(report):
    older = replace(report, reported_at=report.reported_at - timedelta(days=30))
    found_by_section = replace(report, error_code="",
                               reported_at=report.reported_at - timedelta(days=1))
    other_fault = replace(report, error_code="71058", sources=[])
    other_maker = replace(report, manufacturer="FANUC")
    history = [older, report, found_by_section, other_fault, other_maker]

    related = related_reports(history, " abb", "industrial robot", {"37206"})
    assert related == [report, found_by_section, older]


def test_no_codes_means_no_related_reports(report):
    assert related_reports([report], "ABB", "Industrial Robot", {"", " "}) == []
