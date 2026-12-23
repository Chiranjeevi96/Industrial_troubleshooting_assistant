"""Checks on the test questions file, so the measuring stick itself can be trusted."""

import pandas as pd
import pytest

from troubleshooter.evaluation import (
    accepted_codes,
    evaluate,
    first_correct_rank,
    load_test_questions,
)
from troubleshooter.sections import split_into_sections


@pytest.fixture(scope="module")
def questions():
    return load_test_questions()


def test_there_are_at_least_30_questions(questions):
    assert len(questions) >= 30


def test_question_ids_are_unique(questions):
    assert questions["question_id"].is_unique


def test_every_question_has_a_description_and_an_expected_code(questions):
    assert (questions["fault_description"] != "").all()
    assert (questions["expected_code"] != "").all()


def test_accepted_codes_include_the_alternatives():
    assert accepted_codes("34402", "39460 50022") == {"34402", "39460", "50022"}
    assert accepted_codes("71058", "") == {"71058"}


@pytest.fixture(scope="module")
def manual_events(abb_pages):
    """Event code -> title for every event message in the ABB manual."""
    return {s.number: s.title for s in split_into_sections(abb_pages) if s.kind == "event"}


def test_every_accepted_code_exists_in_the_manual(questions, manual_events):
    unknown = [
        (q.question_id, code)
        for q in questions.itertuples()
        for code in accepted_codes(q.expected_code, q.also_accepted)
        if code not in manual_events
    ]
    assert unknown == []


def test_no_question_copies_its_expected_event_title(questions, manual_events):
    # A question that repeats the manual's title would make the search look better than it is.
    copied = [
        q.question_id
        for q in questions.itertuples()
        if manual_events[q.expected_code].lower() in q.fault_description.lower()
    ]
    assert copied == []


def test_first_correct_rank():
    assert first_correct_rank(["111", "222", "333"], {"333", "999"}) == 3
    assert first_correct_rank(["111"], {"222"}) is None


def test_evaluate_scores_hits_and_mrr():
    questions = pd.DataFrame(
        {
            "question_id": ["Q1", "Q2", "Q3"],
            "fault_description": ["first", "second", "third"],
            "expected_code": ["A", "B", "C"],
            "also_accepted": ["", "", ""],
        }
    )
    answers = {"first": ["A", "X"], "second": ["X", "Y", "B"], "third": ["X", "Y"]}
    results, summary = evaluate(lambda text: answers[text], questions)

    assert results["rank"].tolist() == [1, 3, pd.NA]
    assert summary["hit@1"] == pytest.approx(1 / 3)
    assert summary["hit@3"] == pytest.approx(2 / 3)
    assert summary["MRR"] == pytest.approx((1 + 1 / 3 + 0) / 3)


def test_alternative_code_counts_as_correct():
    questions = pd.DataFrame(
        {"question_id": ["Q1"], "fault_description": ["dip"],
         "expected_code": ["34402"], "also_accepted": ["39460 50022"]}
    )
    _, summary = evaluate(lambda text: ["50022"], questions)
    assert summary["hit@1"] == 1.0
