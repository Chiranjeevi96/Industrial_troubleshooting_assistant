"""Split manual pages into sections: one per event message or numbered heading."""

import re
from dataclasses import dataclass, field

from troubleshooter.manual_reader import ManualPage

# Event message heading, e.g. "71058, Lost communication with I/O unit".
# ABB uses both 5-digit (71058) and 6-digit (110006) event codes.
EVENT_HEADING = re.compile(r"^(\d{5,6}), (.+)$")

# Numbered section heading, e.g. "3.2. Controller not responding" or "1.5.2 DANGER - Live voltage".
SECTION_HEADING = re.compile(r"^(\d+(?:\.\d+)+)\.?\s+([A-Z].+)$")


@dataclass
class ManualSection:
    """One self-contained part of a manual and the page where it starts."""

    kind: str  # "event" or "section"
    number: str  # event code (e.g. "71058") or section number (e.g. "3.2")
    title: str
    page: str
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def split_into_sections(pages: list[ManualPage]) -> list[ManualSection]:
    """Group the lines of a manual into sections.

    A new section starts at every event heading and every numbered heading.
    Sections continue across page breaks and keep the page where they start.
    A numbered heading seen before (reprinted at the top of a later page)
    does not start a new section: the lines after it go back to the original.
    Lines before the first heading and headings with no text are dropped.
    """
    sections = []
    seen_headings = {}  # (number, title) -> the section that heading started
    current = None

    for page in pages:
        for line in page.lines:
            event = EVENT_HEADING.match(line)
            heading = SECTION_HEADING.match(line)
            if event:
                code, title = event.groups()
                current = ManualSection("event", code, title.rstrip("."), page.page)
                sections.append(current)
            elif heading:
                if heading.groups() in seen_headings:
                    current = seen_headings[heading.groups()]  # reprinted heading
                    continue
                number, title = heading.groups()
                current = ManualSection("section", number, title, page.page)
                seen_headings[(number, title)] = current
                sections.append(current)
            elif current is not None:
                current.lines.append(line)

    return [section for section in sections if section.lines]


def _repeats(current: ManualSection | None, number_and_title: tuple[str, str]) -> bool:
    """True if a heading is the current section's heading printed again on a new page."""
    if current is None or current.kind != "section":
        return False
    return (current.number, current.title) == number_and_title
