"""Tests for the maintenance report PDF, read back with pypdf to check what it says."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from pypdf import PdfReader

from troubleshooter.maintenance_report import MaintenanceReport, ManualSource
from troubleshooter.report_pdf import format_time, pdf_safe, report_pdf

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
        actions_taken="Reseated and secured the connector, tested the pendant",
        result="Fixed",
        downtime_minutes=35,
        sources=[ManualSource("37206", "Power fault: 12V TPU supply", "164",
                              "3HAC020738-001 Rev K")],
        ai_answer_shown=True,
    )


def pdf_text(pdf: bytes) -> str:
    """All the text in the PDF, as a reader would extract it."""
    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)


def test_report_is_a_pdf_with_every_part_of_the_report(report):
    pdf = report_pdf(report)
    assert pdf.startswith(b"%PDF-")
    text = pdf_text(pdf)
    for expected in [
        "Maintenance report MR-20261223-141502",
        "23 Dec 2026, 14:15 (UTC+05:30)",
        "Plant 1 / Line 3 / R-12",
        "Loose 12V supply connector",
        "35 minutes",
        "Fixed",
        "Power fault: 12V TPU supply, page 164 (3HAC020738-001 Rev K)",
        "AI answer shown to the engineer: Yes",
        "Engineer: A. Engineer",
    ]:
        assert expected in text


def test_empty_optional_fields_say_none(report):
    text = pdf_text(report_pdf(replace(report, sources=[], parts_replaced="", follow_up="")))
    assert "Parts replaced" in text
    assert "None" in text


def test_symbols_from_emails_and_phones_do_not_break_the_pdf(report):
    awkward = replace(report, root_cause="Cable – worn → replaced “quickly”, 温度")
    assert "Cable - worn -> replaced \"quickly\", ??" in pdf_text(report_pdf(awkward))


def test_pdf_safe_keeps_western_european_characters():
    assert pdf_safe("40 °C, café") == "40 °C, café"


def test_time_shows_its_offset_from_utc():
    moment = datetime(2026, 1, 5, 9, 0, tzinfo=INDIA_TIME)
    assert format_time(moment) == "05 Jan 2026, 09:00 (UTC+05:30)"


def test_a_long_report_runs_onto_more_pages(report):
    long_report = replace(report, actions_taken="Checked every connector on the line. " * 150)
    assert len(PdfReader(BytesIO(report_pdf(long_report))).pages) >= 2
