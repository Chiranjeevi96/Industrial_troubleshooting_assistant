"""Tests that run the Streamlit screen without opening a browser."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from troubleshooter.answers import LLMUnavailable
from troubleshooter.maintenance_report import MaintenanceReport
from troubleshooter.manual_store import SECTIONS_FILE
from troubleshooter.report_history import load_reports, save_report
from troubleshooter.vector_search import DEFAULT_MODEL, embeddings_path

APP_FILE = str(Path(__file__).parent.parent / "app.py")


class FakeLLM:
    """A stand-in model: the same reply, or the same error, every time."""

    name = "fake-model"

    def __init__(self, reply="", error=""):
        self.reply = reply
        self.error = error
        self.calls = 0

    def generate(self, system, prompt):
        self.calls += 1
        if self.error:
            raise LLMUnavailable(self.error)
        return self.reply


@pytest.fixture(autouse=True)
def models(monkeypatch):
    """The app tests never call a real model. A test sets models.llm to a stand-in.

    Also records whether the app allowed online models each time it asked for one.
    """
    state = SimpleNamespace(llm=None, allow_online=[])

    def fake_load_llm(allow_online=True, env_file=None):
        state.allow_online.append(allow_online)
        return state.llm if allow_online else None

    monkeypatch.setattr("troubleshooter.llm_setup.load_llm", fake_load_llm)
    return state


@pytest.fixture(autouse=True)
def history_file(tmp_path, monkeypatch):
    """Reports saved by the app tests go to a temporary file, never the real history."""
    path = tmp_path / "report_history.jsonl"
    monkeypatch.setattr("troubleshooter.report_history.HISTORY_FILE", path)
    return path


def run_app():
    """Start the app the way Streamlit would and return it for checking."""
    app = AppTest.from_file(APP_FILE)
    app.run()
    return app


def submit(app, manufacturer="", equipment_type=None, error_code="", description="",
           controller_model="", online=True, timeout=10):
    """Fill in the form like an engineer would and press the button."""
    app.text_input[0].input(manufacturer)
    app.selectbox[0].select(equipment_type)
    app.text_input[1].input(controller_model)
    app.text_input[2].input(error_code)
    app.text_area[0].input(description)
    app.toggle[0].set_value(online)
    app.button[0].click()
    app.run(timeout=timeout)
    return app


def fill_report(app, engineer="A. Engineer", asset_id="Plant 1 / Line 3 / R-12",
                root_cause="Loose connector", actions_taken="Reseated the connector",
                result="Fixed", follow_up="", downtime=30, sources_used=None):
    """Fill in the maintenance report below the results and press Save.

    sources_used replaces the pre-selected manual sections when given.
    """
    app.text_input(key="engineer").input(engineer)
    app.text_input(key="asset_id").input(asset_id)
    app.text_area(key="root_cause").input(root_cause)
    app.text_area(key="actions_taken").input(actions_taken)
    app.number_input(key="downtime").set_value(downtime)
    app.selectbox(key="result").select(result)
    app.text_area(key="follow_up").input(follow_up)
    if sources_used is not None:
        app.multiselect(key="sources_used").set_value(sources_used)
    app.button(key="save_report").click()
    app.run(timeout=30)
    return app


def expander_labels(app):
    return [expander.label for expander in app.expander]


def shown_text(elements):
    """All the text of one kind of element (markdown, info, warning...) on the screen."""
    return "\n".join(element.value for element in elements)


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


def test_results_stay_on_screen_when_the_page_is_redrawn():
    app = submit(run_app(), "ABB", "Industrial Robot", "71058")
    app.run()
    assert "1 matching fault(s) found." in app.success[0].value


def test_report_is_saved_and_offered_as_a_pdf(history_file):
    app = fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"))
    assert not app.exception
    assert "saved on this machine" in shown_text(app.success)
    assert [button.label for button in app.download_button] == ["Download the report as PDF"]

    reports, _ = load_reports(history_file)
    assert len(reports) == 1
    saved = reports[0]
    assert saved.error_code == "71058"
    assert saved.engineer == "A. Engineer"
    assert saved.downtime_minutes == 30
    assert saved.reported_at.utcoffset() is not None
    assert not saved.ai_answer_shown


def test_a_saved_report_cannot_be_saved_twice(history_file):
    app = fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"))
    app.run()
    assert not [button for button in app.button if button.key == "save_report"]
    assert len(load_reports(history_file)[0]) == 1


def test_incomplete_report_lists_what_is_missing_and_is_not_saved(history_file):
    app = fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"),
                      engineer=" ", root_cause="")
    errors = shown_text(app.error)
    assert "Engineer name is missing." in errors
    assert "Root cause found is missing." in errors
    assert not history_file.exists()


def test_follow_up_is_required_unless_the_fault_is_fixed(history_file):
    app = fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"), result="Escalated")
    assert "Follow-up needed is required" in shown_text(app.error)
    assert not history_file.exists()


def test_earlier_report_for_the_same_code_is_shown(history_file):
    earlier = MaintenanceReport(
        reported_at=datetime(2026, 11, 2, 9, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        manufacturer="ABB", equipment_type="Industrial Robot", controller_model="IRC5",
        error_code="71058", fault_description="", engineer="B. Engineer",
        asset_id="Plant 2 / Line 1 / R-7", root_cause="DeviceNet cable damaged",
        actions_taken="Replaced the cable", result="Fixed", downtime_minutes=50,
    )
    save_report(earlier, history_file)
    app = submit(run_app(), "ABB", "Industrial Robot", "71058")
    assert "Earlier reports for this fault" in [header.value for header in app.subheader]
    assert any("Plant 2 / Line 1 / R-7" in label for label in expander_labels(app))
    assert "DeviceNet cable damaged" in shown_text(app.text)


def test_a_new_search_clears_the_last_repair_but_keeps_the_engineer():
    app = fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"))
    app = submit(app, "ABB", "Industrial Robot", "20010")
    assert app.text_area(key="root_cause").value == ""
    assert app.text_input(key="asset_id").value == ""
    assert app.text_input(key="engineer").value == "A. Engineer"


def test_code_alone_does_not_ask_the_model(models):
    models.llm = FakeLLM("Anything [1].")
    submit(run_app(), "ABB", "Industrial Robot", "71058")
    assert models.llm.calls == 0


# The tests below depend on what has been built on this machine, so each one
# only runs in the situation it checks.
manual_built = SECTIONS_FILE.exists()
embeddings_built = manual_built and embeddings_path(DEFAULT_MODEL).exists()
needs_manual = pytest.mark.skipif(not manual_built, reason="manual sections not built")

# With an error code and a description, the code's manual section (71058, page 315)
# is always the first one given to the model, with or without the embeddings.
IO_PROBLEM = {"error_code": "71058", "description": "One of the I/O boards stopped talking"}


def ask_about_io_problem(online=True):
    """Submit the I/O problem (code and description) and return the screen."""
    return submit(run_app(), "ABB", "Industrial Robot", **IO_PROBLEM, online=online, timeout=120)


@needs_manual
def test_manual_text_shown_for_code_without_a_fault_record():
    app = submit(run_app(), "ABB", "Industrial Robot", "71061")
    assert not app.warning
    assert expander_labels(app)[0] == "71061: Communication failure on I/O bus"


@pytest.mark.skipif(manual_built, reason="manual sections are built")
def test_hint_shown_when_manual_not_built():
    app = submit(run_app(), "ABB", "Industrial Robot", "71058")
    assert "python -m troubleshooter.manual_store" in shown_text(app.info)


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
    assert "python -m troubleshooter.vector_search" in shown_text(app.info)


@needs_manual
def test_checked_answer_is_shown_with_its_sources(models):
    models.llm = FakeLLM("Reconnect the I/O unit cabling [1].")
    app = ask_about_io_problem()
    assert not app.exception
    markdown = shown_text(app.markdown)
    assert "Reconnect the I/O unit cabling [1]." in markdown
    assert "[1] 71058: Lost communication with I/O unit, page 315" in markdown
    assert "Written by fake-model" in shown_text(app.caption)


@needs_manual
def test_no_answer_when_the_sections_do_not_fit(models):
    models.llm = FakeLLM("NO_MATCH")
    app = ask_about_io_problem()
    assert "do not describe this problem" in shown_text(app.info)


@needs_manual
def test_answer_citing_unknown_sections_is_not_shown(models):
    models.llm = FakeLLM("Replace the controller [7].")
    app = ask_about_io_problem()
    assert "could not be checked" in shown_text(app.warning)
    assert "Replace the controller" not in shown_text(app.markdown)


@needs_manual
def test_manual_sections_still_shown_when_the_model_is_unavailable(models):
    models.llm = FakeLLM(error="Gemini could not be reached (no network or no reply).")
    app = ask_about_io_problem()
    assert "could not be reached" in shown_text(app.warning)
    assert any("71058" in label for label in expander_labels(app))


@needs_manual
def test_online_off_means_no_online_model_is_used(models):
    models.llm = FakeLLM("Anything [1].")
    app = ask_about_io_problem(online=False)
    assert models.allow_online == [False]
    assert models.llm.calls == 0
    assert "Online AI is off" in shown_text(app.info)


@needs_manual
def test_hint_shown_when_no_model_is_set_up(models):
    app = ask_about_io_problem()
    assert "GEMINI_API_KEY" in shown_text(app.info)


@needs_manual
def test_report_keeps_only_the_sections_the_ai_answer_cited(models, history_file):
    models.llm = FakeLLM("Reconnect the I/O unit cabling [1].")
    fill_report(ask_about_io_problem())
    saved = load_reports(history_file)[0][0]
    assert [source.number for source in saved.sources] == ["71058"]
    assert saved.sources[0].page == "315"
    assert saved.ai_answer_shown


@needs_manual
def test_without_an_ai_answer_the_error_codes_section_is_chosen(history_file):
    fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"))
    saved = load_reports(history_file)[0][0]
    assert [source.number for source in saved.sources] == ["71058"]
    assert not saved.ai_answer_shown


@needs_manual
def test_engineer_can_remove_a_section_that_did_not_apply(history_file):
    fill_report(submit(run_app(), "ABB", "Industrial Robot", "71058"), sources_used=[])
    assert load_reports(history_file)[0][0].sources == []


@needs_manual
def test_the_model_is_not_asked_again_when_the_page_is_redrawn(models):
    models.llm = FakeLLM("Reconnect the I/O unit cabling [1].")
    app = ask_about_io_problem()
    app.run()
    assert models.llm.calls == 1
