"""Tests for the BM25 keyword search."""

import pandas as pd
import pytest

from troubleshooter.keyword_search import KeywordSearch


@pytest.fixture
def search():
    sections = pd.DataFrame(
        {
            "number": ["71058", "37097", "37098", "20010"],
            "title": ["Lost communication with I/O unit", "Brake short circuit fault",
                      "Brake open circuit fault", "Emergency stop state"],
            "text": ["The I/O unit stopped communicating.", "Short circuit on the brakes.",
                     "Open circuit on the brakes.", "The emergency stop circuit was broken."],
        }
    )
    return KeywordSearch(sections)


def test_best_match_comes_first(search):
    assert search.search("brakes short circuit")["number"].iloc[0] == "37097"


def test_different_word_forms_still_match(search):
    # "shorted" only matches "short" because words are reduced to their stem.
    assert search.search("brake shorted")["number"].iloc[0] == "37097"


def test_scores_are_in_descending_order(search):
    scores = search.search("emergency stop circuit", k=4)["score"].tolist()
    assert scores == sorted(scores, reverse=True)


def test_only_sections_sharing_a_word_are_returned(search):
    assert search.search("circuit", k=10)["number"].tolist() == ["37097", "37098", "20010"]


def test_equal_scores_are_ordered_by_section_number():
    twins = pd.DataFrame(
        {"number": ["200", "100"], "title": ["Fan fault", "Fan fault"], "text": ["Fan", "Fan"]}
    )
    assert KeywordSearch(twins).search("fan")["number"].tolist() == ["100", "200"]


def test_query_with_no_known_words_returns_nothing(search):
    assert search.search("the and is").empty
    assert search.search("hydraulic").empty
