"""Tests for turning manual text into readable Markdown."""

from troubleshooter.formatting import manual_text_to_markdown


def test_broken_lines_are_joined_into_one_paragraph():
    text = "Description\nThe previously working communication with I/O unit\nhas been lost."
    assert manual_text_to_markdown(text) == (
        "**Description**\n\nThe previously working communication with I/O unit has been lost."
    )


def test_numbered_steps_stay_separate_and_keep_their_wrapped_lines():
    text = "Recommended actions\n1) Acknowledge the fault and resume by pressing\nthe Start button.\n2) Check the load."
    assert manual_text_to_markdown(text) == (
        "**Recommended actions**\n\n"
        "1) Acknowledge the fault and resume by pressing the Start button.\n\n"
        "2) Check the load."
    )


def test_bullets_become_markdown_bullets():
    assert manual_text_to_markdown("• Check the fuse\n-Replace the board") == (
        "- Check the fuse\n\n- Replace the board"
    )


def test_numbers_inside_sentences_are_not_treated_as_steps():
    assert manual_text_to_markdown("Wait\n1.5 seconds before restarting") == (
        "Wait 1.5 seconds before restarting"
    )
