"""Tests for reading manuals page by page."""

from pathlib import Path

import pytest

from troubleshooter.manual_reader import (
    MANUAL_LIST_COLUMNS,
    ManualError,
    clean_page_lines,
    load_manual_list,
    read_manual,
)

DATA_FOLDER = Path(__file__).parent.parent / "data"
ABB_MANUAL = DATA_FOLDER / "manuals" / "ABB_IRC5_Troubleshooting_3HAC020738-001_RevK.pdf"

# The ABB manual is copyrighted and not in the repository, so tests that need
# it only run on a machine where it has been downloaded.
needs_abb_manual = pytest.mark.skipif(
    not ABB_MANUAL.exists(), reason="ABB manual not downloaded to data/manuals/"
)

SAMPLE_PAGE = """6 Trouble shooting by Event log
3153HAC020738-001  Revision: K
© Copyright 2005-2010 ABB. All rights reserved.
71058, Lost communication with I/O unit
Description

The previously working communication has been lost."""


def test_clean_page_lines_removes_header_footer_and_copyright():
    lines = clean_page_lines(SAMPLE_PAGE, "3HAC020738-001")
    assert lines == [
        "71058, Lost communication with I/O unit",
        "Description",
        "The previously working communication has been lost.",
    ]


def test_clean_page_lines_keeps_numbered_lines_below_the_top():
    text = "First line\nSecond line\nThird line\n2 Make sure the cable is connected"
    assert clean_page_lines(text, "3HAC020738-001")[-1] == "2 Make sure the cable is connected"


def test_manual_list_loads():
    manuals = load_manual_list(DATA_FOLDER / "manuals.csv")
    assert list(manuals.columns) == MANUAL_LIST_COLUMNS
    assert not manuals.empty


def test_manual_list_missing_column_is_reported(tmp_path):
    csv_file = tmp_path / "manuals.csv"
    csv_file.write_text("file_name,manufacturer\nmanual.pdf,ABB\n", encoding="utf-8")
    with pytest.raises(ManualError, match="document_id"):
        load_manual_list(csv_file)


@pytest.fixture(scope="module")
def abb_pages():
    """Read the ABB manual once and share the pages between tests (it takes a few seconds)."""
    return read_manual(ABB_MANUAL, "3HAC020738-001", "K")


@needs_abb_manual
def test_abb_manual_pages_use_printed_page_numbers(abb_pages):
    page_315 = next(page for page in abb_pages if page.page == "315")
    assert "71058, Lost communication with I/O unit" in page_315.lines


@needs_abb_manual
def test_table_of_contents_is_skipped(abb_pages):
    assert all(page.lines[0] != "Table of Contents" for page in abb_pages)


@needs_abb_manual
def test_wrong_revision_is_rejected():
    with pytest.raises(ManualError, match="shows revision K"):
        read_manual(ABB_MANUAL, "3HAC020738-001", "AA")


@needs_abb_manual
def test_wrong_document_is_rejected():
    with pytest.raises(ManualError, match="Is this the right manual"):
        read_manual(ABB_MANUAL, "3HAC999999-001", "K")
