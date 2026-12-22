"""Tests for building, saving and loading the manual sections file."""

import pytest

from troubleshooter.manual_reader import ManualError
from troubleshooter.manual_store import (
    build_section_records,
    load_sections,
    save_sections,
    section_records,
)
from troubleshooter.sections import ManualSection, split_into_sections

ABB_MANUAL_DETAILS = {
    "file_name": "ABB_IRC5_Troubleshooting_3HAC020738-001_RevK.pdf",
    "manufacturer": "ABB",
    "equipment_type": "Industrial Robot",
    "controller_model": "IRC5",
    "document_id": "3HAC020738-001",
    "revision": "K",
    "title": "Operating manual - Trouble shooting, IRC5",
}


def test_section_records_carry_the_manual_details():
    section = ManualSection("event", "71058", "Lost communication with I/O unit", "315", ["Text"])
    record = section_records(ABB_MANUAL_DETAILS, [section])[0]
    assert record["section_id"] == "3HAC020738-001_K_event_71058"
    assert record["controller_model"] == "IRC5"
    assert record["page"] == "315"
    assert record["text"] == "Text"


def test_saved_sections_load_back_with_numbers_kept_as_text(tmp_path):
    sections = [
        ManualSection("event", "71058", "Lost communication", "315", ["Line one", "Line two"]),
        ManualSection("section", "3.2", "Controller not responding", "27", ["Check power"]),
    ]
    path = tmp_path / "processed" / "sections.jsonl"
    save_sections(section_records(ABB_MANUAL_DETAILS, sections), path)

    loaded = load_sections(path)
    assert loaded["page"].tolist() == ["315", "27"]
    assert loaded["number"].tolist() == ["71058", "3.2"]
    assert loaded.loc[0, "text"] == "Line one\nLine two"


def test_missing_manual_file_is_reported(tmp_path):
    manual_list = tmp_path / "manuals.csv"
    manual_list.write_text(
        "file_name,manufacturer,equipment_type,controller_model,document_id,revision,title\n"
        "missing.pdf,ABB,Industrial Robot,IRC5,3HAC020738-001,K,Some manual\n",
        encoding="utf-8",
    )
    with pytest.raises(ManualError, match="missing.pdf"):
        build_section_records(manual_list, tmp_path)


def test_abb_section_ids_are_unique(abb_pages):
    records = section_records(ABB_MANUAL_DETAILS, split_into_sections(abb_pages))
    ids = [record["section_id"] for record in records]
    assert len(ids) == len(set(ids))
