"""Turn every manual in the manual list into sections and save them to one file.

Run from the project folder with:  python -m troubleshooter.manual_store
"""

import json
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from troubleshooter.manual_reader import ManualError, load_manual_list, read_manual
from troubleshooter.sections import ManualSection, split_into_sections

DATA_FOLDER = Path(__file__).parent.parent / "data"
MANUAL_LIST = DATA_FOLDER / "manuals.csv"
MANUALS_FOLDER = DATA_FOLDER / "manuals"
SECTIONS_FILE = DATA_FOLDER / "processed" / "manual_sections.jsonl"


def section_records(manual: dict[str, str], sections: list[ManualSection]) -> list[dict]:
    """Label each section with the manual it came from, ready to save."""
    return [
        {
            "section_id": f"{manual['document_id']}_{manual['revision']}_{s.kind}_{s.number}",
            "manufacturer": manual["manufacturer"],
            "equipment_type": manual["equipment_type"],
            "controller_model": manual["controller_model"],
            "document_id": manual["document_id"],
            "revision": manual["revision"],
            "manual_title": manual["title"],
            "kind": s.kind,
            "number": s.number,
            "title": s.title,
            "page": s.page,
            "text": s.text,
        }
        for s in sections
    ]


def build_section_records(manual_list: Path, manuals_folder: Path) -> list[dict]:
    """Read and split every manual in the list. Raises ManualError if a file is missing."""
    manuals = load_manual_list(manual_list).to_dict("records")
    missing = [m["file_name"] for m in manuals if not (manuals_folder / m["file_name"]).exists()]
    if missing:
        raise ManualError(f"Not found in {manuals_folder}: {', '.join(missing)}")

    records = []
    for manual in manuals:
        pages = read_manual(manuals_folder / manual["file_name"], manual["document_id"], manual["revision"])
        records.extend(section_records(manual, split_into_sections(pages)))
    return records


def save_sections(records: list[dict], path: Path) -> None:
    """Write one JSON object per line (JSON Lines), always as UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_sections(path: Path) -> pd.DataFrame:
    """Read the saved sections. dtype=str keeps page "315" and section "3.2" as text."""
    return pd.read_json(path, lines=True, dtype=str)


def main() -> None:
    started = time.perf_counter()
    records = build_section_records(MANUAL_LIST, MANUALS_FOLDER)
    save_sections(records, SECTIONS_FILE)

    counts = Counter((r["document_id"], r["revision"], r["kind"]) for r in records)
    for (document_id, revision, kind), count in sorted(counts.items()):
        print(f"{document_id} rev {revision}: {count} {kind}s")
    print(f"Saved {len(records)} sections to {SECTIONS_FILE} in {time.perf_counter() - started:.1f} s")


if __name__ == "__main__":
    main()
