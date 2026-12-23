"""Tests that run the Streamlit screen without opening a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from troubleshooter.manual_store import SECTIONS_FILE
from troubleshooter.vector_search import DEFAULT_MODEL, embeddings_path

APP_FILE = str(Path(__file__).parent.parent / "app.py")


def run_app():
    """Start the app the way Streamlit would and return it for checking."""
    app = AppTest.from_file(APP_FILE)
    app.run()
    return app


def submit(app, manufacturer="", equipment_type=None, error_code="", description="",
           controller_model="", timeout=10):
    """Fill in the form like an engineer would and press the button."""
    app.text_input[0].input(manufacturer)
    app.selectbox[0].select(equipment_type)
    app.text_input[1].input(controller_model)
    app.text_input[2].input(error_code)
    app.text_area[0].input(description)
    app.button[0].click()
    app.run(timeout=timeout)
    return app


def expander_labels(app):
    return [expander.label for expander in app.expander]


def test_app_starts_without_errors():
    app = run_app()
    assert not app.exception
    assert app.title[0].value == "Industrial Troubleshooting Assistant"


def test_empty_form_lists_missing_fields():
    app = submit(run_app())
    assert "Manufacturer, Equipment type, Error code or fault description" in app.error[0].value


def test_known_fault_is_found():
    app = submit(run_app(), " abb ", "Industrial Robot", "71058")
    assert "1 matching fault(s) found." in app.success[0].value
    assert any("Lost communication with I/O unit" in item.value for item in app.markdown)


def test_unknown_fault_shows_warning():
    app = submit(run_app(), "ABB", "Industrial Robot", "99999")
    assert "No known fault or manual section matches" in app.warning[0].value


# The tests below depend on what has been built on this machine, so each one
# only runs in the situation it checks.
manual_built = SECTIONS_FILE.exists()
embeddings_built = manual_built and embeddings_path(DEFAULT_MODEL).exists()


@pytest.mark.skipif(not manual_built, reason="manual sections not built")
def test_manual_text_shown_for_code_without_a_fault_record():
    app = submit(run_app(), "ABB", "Industrial Robot", "71061")
    assert not app.warning
    assert expander_labels(app)[0] == "71061: Communication failure on I/O bus"


@pytest.mark.skipif(manual_built, reason="manual sections are built")
def test_hint_shown_when_manual_not_built():
    app = submit(run_app(), "ABB", "Industrial Robot", "71058")
    assert "python -m troubleshooter.manual_store" in app.info[0].value


@pytest.mark.skipif(not embeddings_built, reason="embeddings not built")
def test_description_alone_finds_the_manual_section():
    # The first description search loads the embedding model, which takes a while.
    description = ("Pendant went completely dark and the system halted, "
                   "the pendant seems to have lost its power supply")  # test question Q024
    app = submit(run_app(), "ABB", "Industrial Robot", description=description, timeout=120)
    assert not app.exception
    assert any("37206" in label for label in expander_labels(app))


@pytest.mark.skipif(not manual_built or embeddings_built,
                    reason="only checked when sections exist but embeddings do not")
def test_hint_shown_when_embeddings_not_built():
    app = submit(run_app(), "ABB", "Industrial Robot", description="Pendant went dark")
    assert "python -m troubleshooter.vector_search" in app.info[0].value
