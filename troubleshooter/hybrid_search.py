"""Hybrid search: merge the keyword and vector rankings with reciprocal rank fusion (RRF)."""

from collections import defaultdict

import pandas as pd

# The standard RRF constant. A larger value flattens the gap between rank 1 and rank 2,
# so one search being very sure cannot outvote the other on its own.
RRF_K = 60

# How many results each search contributes before they are merged.
CANDIDATES = 20


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Merge several best-first lists of ids into one list of (id, score), best first.

    Each list gives an id 1 / (k + rank) points. An id that several lists rank
    high ends up on top. Equal scores are ordered by id so results are repeatable.
    """
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] += 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


class HybridSearch:
    """Runs a keyword search and a vector search over the same sections and fuses their rankings."""

    def __init__(self, keyword, vector, candidates: int = CANDIDATES):
        self.sections = keyword.sections.set_index("section_id", drop=False)
        self._keyword = keyword
        self._vector = vector
        self._candidates = candidates

    def search(self, query: str, k: int = 5) -> pd.DataFrame:
        """Return the k best sections after fusion, best first, with a "score" column."""
        rankings = [
            self._keyword.search(query, k=self._candidates)["section_id"].tolist(),
            self._vector.search(query, k=self._candidates)["section_id"].tolist(),
        ]
        fused = reciprocal_rank_fusion(rankings)[:k]
        ids = [section_id for section_id, _ in fused]
        return self.sections.loc[ids].reset_index(drop=True).assign(score=[s for _, s in fused])


def load_default_hybrid_search(sections: pd.DataFrame) -> HybridSearch:
    """Hybrid search over these sections, using the default model's saved embeddings.

    Raises FileNotFoundError if the embeddings have not been built yet.
    """
    from troubleshooter.keyword_search import KeywordSearch
    from troubleshooter.vector_search import (
        DEFAULT_MODEL,
        Embedder,
        VectorSearch,
        embeddings_path,
        load_embeddings,
    )

    path = embeddings_path(DEFAULT_MODEL)
    if not path.exists():
        raise FileNotFoundError(path)
    vectors = load_embeddings(path, sections["section_id"].tolist())
    vector = VectorSearch(sections, Embedder(DEFAULT_MODEL), vectors=vectors)
    return HybridSearch(KeywordSearch(sections), vector)
