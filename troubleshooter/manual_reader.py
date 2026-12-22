"""Read manufacturer manuals page by page, keeping only the real content."""

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

MANUAL_LIST_COLUMNS = [
    "file_name",
    "manufacturer",
    "equipment_type",
    "controller_model",
    "document_id",
    "revision",
    "title",
]

# Pages that list headings rather than content.
SKIPPED_PAGE_TITLES = ("Table of Contents", "Index")

# If no footer names the document within this many pages, it is the wrong file.
FOOTER_CHECK_PAGES = 10

# Running chapter title printed at the top of pages, e.g. "6 Trouble shooting by Event log".
CHAPTER_HEADER = re.compile(r"^\d+ [A-Z][A-Za-z ,]+$")


class ManualError(ValueError):
    """Raised when the manual list or a manual file is not what it should be."""


@dataclass(frozen=True)
class ManualPage:
    """One page of a manual: its printed page number and its content lines."""

    page: str
    lines: tuple[str, ...]


def load_manual_list(csv_path: str | Path) -> pd.DataFrame:
    """Read the list of manuals to process and check it has every column."""
    manuals = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    missing = [col for col in MANUAL_LIST_COLUMNS if col not in manuals.columns]
    if missing:
        raise ManualError(f"Missing column(s) in {csv_path}: {', '.join(missing)}")
    return manuals[MANUAL_LIST_COLUMNS].apply(lambda column: column.str.strip())


def clean_page_lines(text: str, document_id: str) -> list[str]:
    """Return the content lines of one page, without its header, footer or copyright line."""
    lines = []
    for position, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        if line.startswith("©"):
            continue  # copyright notice printed in the page margin
        if document_id in line and "Revision:" in line:
            continue  # footer: page number, document ID and revision
        if position < 3 and CHAPTER_HEADER.match(line):
            continue  # running chapter title at the top of the page
        lines.append(line)
    return lines


def read_manual(pdf_path: str | Path, document_id: str, revision: str) -> list[ManualPage]:
    """Read every content page of a manual and check it is the expected revision.

    Pages are labelled with the page number printed in the manual, which is
    also what a PDF viewer shows. Raises ManualError as soon as a page footer
    shows a different revision, or if no footer in the first pages names the
    document, so a wrong file is caught in under a second.
    """
    footer = re.compile(re.escape(document_id) + r"\s+Revision:\s*([A-Z]+)")
    reader = PdfReader(pdf_path)
    footer_seen = False
    pages = []

    for index, pdf_page in enumerate(reader.pages):
        text = pdf_page.extract_text()
        for found in footer.findall(text):
            footer_seen = True
            if found != revision:
                raise ManualError(
                    f"{Path(pdf_path).name}: expected {document_id} revision {revision}, "
                    f"but page {reader.page_labels[index]} shows revision {found}"
                )
        if not footer_seen and index + 1 >= FOOTER_CHECK_PAGES:
            raise ManualError(
                f"{Path(pdf_path).name}: no footer in the first {FOOTER_CHECK_PAGES} "
                f"pages mentions {document_id}. Is this the right manual?"
            )
        lines = clean_page_lines(text, document_id)
        if not lines or lines[0] in SKIPPED_PAGE_TITLES:
            continue
        pages.append(ManualPage(page=reader.page_labels[index], lines=tuple(lines)))

    return pages
