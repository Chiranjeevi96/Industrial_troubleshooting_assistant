"""Tests for reciprocal rank fusion and the hybrid search."""

import pandas as pd
import pytest

from troubleshooter.hybrid_search import RRF_K, HybridSearch, reciprocal_rank_fusion
from troubleshooter.keyword_search import KeywordSearch


def test_an_item_ranked_well_by_both_lists_wins():
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "a"]])
    assert fused[0][0] == "b"


def test_fusion_scores_follow_the_formula():
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b"]]))
    assert fused["a"] == pytest.approx(1 / (RRF_K + 1))
    assert fused["b"] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))


def test_items_found_by_only_one_list_are_kept():
    fused = reciprocal_rank_fusion([["a"], ["z"]])
    assert {item for item, _ in fused} == {"a", "z"}


def test_equal_scores_are_ordered_by_id():
    assert [item for item, _ in reciprocal_rank_fusion([["b"], ["a"]])] == ["a", "b"]


class FixedSearch:
    """A stand-in search that always returns the same sections in the same order."""

    def __init__(self, sections: pd.DataFrame, order: list[str]):
        self.sections = sections
        self._order = order

    def search(self, query, k=5):
        return self.sections.set_index("section_id").loc[self._order[:k]].reset_index()


@pytest.fixture
def sections():
    return pd.DataFrame(
        {
            "section_id": ["id_71058", "id_37097", "id_20010"],
            "number": ["71058", "37097", "20010"],
            "title": ["Lost communication with I/O unit", "Brake short circuit fault",
                      "Emergency stop state"],
            "text": ["The I/O unit stopped communicating.", "Short circuit on the brakes.",
                     "The emergency stop circuit was broken."],
        }
    )


def test_hybrid_finds_what_only_the_vector_search_found(sections):
    # Keyword search finds nothing for this wording; the vector search does.
    vector = FixedSearch(sections, ["id_71058", "id_20010"])
    hybrid = HybridSearch(KeywordSearch(sections), vector)
    assert hybrid.search("board not talking")["number"].tolist() == ["71058", "20010"]


def test_hybrid_returns_full_sections_best_first(sections):
    keyword = FixedSearch(sections, ["id_37097", "id_20010"])
    vector = FixedSearch(sections, ["id_20010", "id_37097"])
    results = HybridSearch(keyword, vector).search("brake", k=2)
    assert set(results.columns) >= {"number", "title", "text", "score"}
    assert results["score"].tolist() == sorted(results["score"], reverse=True)
    assert len(results) == 2
