"""Tests for checking the AI answers on test questions, with stand-in search and model."""

import pandas as pd
import pytest

from troubleshooter.answer_evaluation import evaluate_answers, format_report, judge
from troubleshooter.answers import Answer, LLMUnavailable

SECTIONS = pd.DataFrame(
    {
        "number": ["37206", "20224", "20203"],
        "title": ["Power fault: 12V TPU", "Enabling Device conflict", "Enabling Device open"],
        "text": ["Check power supply.", "Release the enabling device.", "Close it."],
    }
)


def answer(text="", found=True, cited=(), unknown=()):
    return Answer(text=text, model="fake", found=found, cited=cited, unknown=unknown)


@pytest.mark.parametrize(
    ("given", "outcome"),
    [
        (answer("Check power [1].", cited=(1,)), "right"),
        (answer("Release it [2].", cited=(2,)), "wrong"),
        (answer(found=False), "no match"),
        (answer("Replace it [5].", cited=(5,), unknown=(5,)), "unchecked"),
        (answer("No sources."), "unchecked"),
    ],
)
def test_each_answer_gets_the_right_outcome(given, outcome):
    assert judge(given, SECTIONS, correct={"37206"}) == outcome


class ScriptedLLM:
    """Gives the replies in order, or raises LLMUnavailable when a reply is None."""

    name = "scripted"

    def __init__(self, replies):
        self.replies = list(replies)

    def generate(self, system, prompt):
        reply = self.replies.pop(0)
        if reply is None:
            raise LLMUnavailable("Free limit reached.")
        return reply


QUESTIONS = pd.DataFrame(
    {
        "question_id": ["Q1", "Q2", "Q3"],
        "fault_description": ["Pendant dark", "Robot stops", "Gripper drops parts"],
        "expected_code": ["37206", "71058", "20203"],
        "also_accepted": ["", "", ""],
    }
)


def test_answers_are_judged_against_the_sections_sent():
    llm = ScriptedLLM(["Power fault [1].", "NO_MATCH", "Release it [2]."])
    results, stopped = evaluate_answers(llm, lambda description: SECTIONS, QUESTIONS)
    assert stopped == ""
    assert results["outcome"].tolist() == ["right", "no match", "wrong"]
    assert results["right_section_sent"].tolist() == [True, False, True]
    assert results["cited_codes"].tolist() == ["37206", "", "20224"]


def test_run_stops_at_the_first_unavailable_answer():
    llm = ScriptedLLM(["Power fault [1].", None, "Never asked [1]."])
    results, stopped = evaluate_answers(llm, lambda description: SECTIONS, QUESTIONS)
    assert len(results) == 1
    assert stopped == "Stopped at Q2: Free limit reached."


def test_report_splits_by_whether_the_search_found_the_right_section():
    results = pd.DataFrame(
        {
            "right_section_sent": [True, True, False, False],
            "outcome": ["right", "wrong", "no match", "no match"],
        }
    )
    report = format_report(results)
    assert "found the right section for 2 questions" in report
    assert "missed the right section for 2 questions" in report
    assert "cited the right section       1 (50%)" in report
    assert "said nothing matches          2 (100%)" in report
