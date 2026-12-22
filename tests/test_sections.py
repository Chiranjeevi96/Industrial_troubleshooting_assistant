"""Tests for splitting manual pages into sections."""

from collections import Counter

import pytest

from troubleshooter.manual_reader import ManualPage
from troubleshooter.sections import split_into_sections


def make_pages(*pages):
    """Build ManualPage objects from (page number, [lines]) pairs."""
    return [ManualPage(page=number, lines=tuple(lines)) for number, lines in pages]


def test_each_event_heading_starts_a_section():
    pages = make_pages(
        ("315", ["71058, Lost communication with I/O unit", "Description", "Lost.",
                 "71061, Communication failure on I/O bus", "Description", "Failed."]),
    )
    sections = split_into_sections(pages)
    assert [(s.number, s.title) for s in sections] == [
        ("71058", "Lost communication with I/O unit"),
        ("71061", "Communication failure on I/O bus"),
    ]
    assert sections[0].text == "Description\nLost."


def test_six_digit_event_codes_are_recognised():
    pages = make_pages(("346", ["110006, Process Supervision Phase POST1", "Description"]))
    assert split_into_sections(pages)[0].number == "110006"


def test_trailing_full_stop_is_removed_from_event_titles():
    pages = make_pages(("172", ["38213, Battery charge low.", "Description"]))
    assert split_into_sections(pages)[0].title == "Battery charge low"


def test_numbered_headings_start_sections():
    pages = make_pages(
        ("27", ["3.2. Controller not responding", "Check the power."]),
        ("17", ["1.5.2 DANGER - Live voltage inside Drive Module!", "Switch off first."]),
    )
    sections = split_into_sections(pages)
    assert [(s.kind, s.number) for s in sections] == [("section", "3.2"), ("section", "1.5.2")]


def test_section_continues_across_pages_and_keeps_its_start_page():
    pages = make_pages(
        ("59", ["4.4.2 Trouble shooting DSQC 661", "Step one."]),
        ("60", ["4.4.2 Trouble shooting DSQC 661", "Step two."]),
    )
    sections = split_into_sections(pages)
    assert len(sections) == 1
    assert sections[0].page == "59"
    assert sections[0].text == "Step one.\nStep two."


def test_heading_reprinted_after_another_heading_goes_back_to_the_original():
    pages = make_pages(
        ("65", ["5.1.1 LEDs in the Control Module", "5 Descriptions and background information",
                "5.1 Indications", "5.1.1 LEDs in the Control Module", "General"]),
    )
    sections = split_into_sections(pages)
    assert [s.number for s in sections] == ["5.1.1"]
    assert sections[0].text.endswith("General")


def test_lines_before_first_heading_and_empty_headings_are_dropped():
    pages = make_pages(("1", ["Cover text", "1.5 Safe Trouble Shooting", "1.5.1 DANGER - Brakes",
                              "Brakes may release."]))
    sections = split_into_sections(pages)
    assert [s.number for s in sections] == ["1.5.1"]


@pytest.fixture(scope="module")
def abb_sections(abb_pages):
    return split_into_sections(abb_pages)


def test_abb_manual_event_count(abb_sections):
    # Fixed by the manual revision; a drop here means headings are being missed.
    events = [s for s in abb_sections if s.kind == "event"]
    assert len(events) == 3521


def test_abb_manual_has_no_duplicate_sections(abb_sections):
    numbers = Counter((s.kind, s.number) for s in abb_sections)
    assert [key for key, count in numbers.items() if count > 1] == []


@pytest.mark.parametrize(
    "code, page",
    [("71058", "315"), ("20010", "103"), ("20252", "122"), ("50204", "290"), ("38213", "172")],
)
def test_fault_records_point_to_the_right_manual_page(abb_sections, code, page):
    section = next(s for s in abb_sections if s.kind == "event" and s.number == code)
    assert section.page == page
