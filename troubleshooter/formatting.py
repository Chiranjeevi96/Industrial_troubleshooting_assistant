"""Turn manual text extracted from a PDF into readable Markdown for the app."""

import re

# Labels ABB uses inside every event message.
SUBHEADINGS = ("Description", "Consequences", "Probable causes", "Recommended actions")

NUMBERED_STEP = re.compile(r"^(\d+[.)])\s+")  # "1. Check..." or "1) Check..."
BULLET = re.compile(r"^[-•]\s*")  # "- Check..." or "• Check..."


def manual_text_to_markdown(text: str) -> str:
    """Rejoin sentences the PDF broke across lines and keep the manual's structure.

    Subheadings become bold, numbered steps and bullets stay on their own
    lines, and every other line is joined to the paragraph it belongs to.
    """
    blocks = []
    start_new_block = True

    for line in text.splitlines():
        if line in SUBHEADINGS:
            blocks.append(f"**{line}**")
            start_new_block = True
        elif step := NUMBERED_STEP.match(line):
            blocks.append(f"{step.group(1)} {line[step.end():]}")
            start_new_block = False
        elif bullet := BULLET.match(line):
            blocks.append(f"- {line[bullet.end():]}")
            start_new_block = False
        elif start_new_block or not blocks:
            blocks.append(line)
            start_new_block = False
        else:
            blocks[-1] += " " + line

    return "\n\n".join(blocks)
