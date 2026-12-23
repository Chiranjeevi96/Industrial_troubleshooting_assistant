"""Keyword search (BM25) over manual sections: the baseline the meaning-based search must beat."""

import bm25s
import numpy as np
import pandas as pd
import Stemmer

# Reduces words to their stem, so "shorted", "shorts" and "short" all match.
STEMMER = Stemmer.Stemmer("english")


def section_texts(sections: pd.DataFrame) -> list[str]:
    """The text each section is searched by: its title followed by its body."""
    return (sections["title"] + "\n" + sections["text"]).tolist()


def _tokenize(texts: list[str], return_ids: bool = True):
    """Split texts into stemmed lowercase words, dropping common words like "the" and "is"."""
    return bm25s.tokenize(
        texts, stopwords="en", stemmer=STEMMER, return_ids=return_ids, show_progress=False
    )


class KeywordSearch:
    """A BM25 index over manual sections, built once and searched many times."""

    def __init__(self, sections: pd.DataFrame):
        self.sections = sections.reset_index(drop=True)
        self._numbers = self.sections["number"].to_numpy()
        self._index = bm25s.BM25()
        self._index.index(_tokenize(section_texts(self.sections)), show_progress=False)

    def search(self, query: str, k: int = 5) -> pd.DataFrame:
        """Return up to k matching sections, best first, with a "score" column.

        Sections that share no words with the query are left out. Equal
        scores are ordered by section number, so results are the same on
        every computer.
        """
        words = _tokenize([query], return_ids=False)[0]
        scores = self._index.get_scores(words) if words else np.zeros(len(self.sections))
        best_first = np.lexsort((self._numbers, -scores))[:k]
        best_first = best_first[scores[best_first] > 0]
        return self.sections.iloc[best_first].reset_index(drop=True).assign(score=scores[best_first])
