"""Tests that run the Streamlit screen without opening a browser."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from troubleshooter.manual_store import SECTIONS_FILE

APP_FILE = str(Path(__file__).parent.parent / "app.py")


def run_app():
    """Start the app the way Streamlit would and return it for checking."""
    app = AppTest.from_file(APP_FILE)
    app.run()
    return app


def submit(app, manufacturer="", equipment_type=None, error_code="", controller_model=""):
    """Fill in the form like an engineer would and press the button."""
    app.text_input[0].input(manufacturer)
    app.selectbox[0].select(equipment_type)
    app.text_input[1].input(controller_model)
    app.text_input[2].input(error_code)
    app.button[0].click()
    app.run()
    return app


def test_app_starts_without_errors():
    app = run_app()
    assert not app.exception
    assert app.title[0].value == "Industrial Troubleshooting Assistant"


def test_empty_form_lists_missing_fields():
    app = submit(run_app())
    assert "Manufacturer, Equipment type, Error code" in app.error[0].value


def test_known_fault_is_found():
    app = submit(run_app(), " abb ", "Industrial Robot", "71058")
    assert "1 matching fault(s) found." in app.success[0].value
    assert any("Lost communication with I/O unit" in item.value for item in app.markdown)


def test_unknown_fault_shows_warning():
    app = submit(run_app(), "ABB", "Industrial Robot", "99999")
    assert "No known fault or manual section matches" in app.warning[0].value


# The two tests below depend on whether the manual sections have been built
# on this machine (python -m troubleshooter.manual_store), so each one only
# runs in the situation it checks.
manual_built = SECTIONS_FILE.exists()


@pytest.mark.skipif(not manual_built, reason="manual sections not built")
def test_manual_text_shown_for_code_without_a_fault_record():
    app = submit(run_app(), "ABB", "Industrial Robot", "71061")
    assert not app.warning
    assert app.expander[0].label == "71061: Communication failure on I/O bus"


@pytest.mark.skipif(manual_built, reason="manual sections are built")
def test_hint_shown_when_manual_not_built():
    app = submit(run_app(), "ABB", "Industrial Robot", "71058")
    assert "python -m troubleshooter.manual_store" in app.info[0].value
