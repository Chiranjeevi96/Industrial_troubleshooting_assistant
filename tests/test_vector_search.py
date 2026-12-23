"""Tests for the vector search, using a small stand-in embedder instead of a real model."""

import sys
import zlib
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from troubleshooter.vector_search import (
    VectorSearch,
    embeddings_path,
    load_embeddings,
    load_sentence_model,
    save_embeddings,
)


class StandInEmbedder:
    """Gives each word a fixed slot in a 64-number vector. Crude, but predictable for tests."""

    def __init__(self):
        self.documents_embedded = 0

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(64)
        for word in text.lower().split():
            vector[zlib.crc32(word.strip(".,").encode()) % 64] += 1
        return vector / np.linalg.norm(vector)

    def embed_documents(self, texts):
        self.documents_embedded += len(texts)
        return np.array([self._vector(t) for t in texts])

    def embed_query(self, text):
        return self._vector(text)


@pytest.fixture
def sections():
    return pd.DataFrame(
        {
            "section_id": ["doc_K_event_71058", "doc_K_event_37097", "doc_K_event_20010"],
            "number": ["71058", "37097", "20010"],
            "title": ["Lost communication with I/O unit", "Brake short circuit fault",
                      "Emergency stop state"],
            "text": ["The I/O unit stopped communicating.", "Short circuit on the brakes.",
                     "The emergency stop circuit was broken."],
        }
    )


def test_closest_section_comes_first(sections):
    search = VectorSearch(sections, StandInEmbedder())
    assert search.search("brake short circuit")["number"].iloc[0] == "37097"


def test_scores_are_cosine_similarities_best_first(sections):
    scores = VectorSearch(sections, StandInEmbedder()).search("emergency stop", k=3)["score"]
    assert scores.tolist() == sorted(scores, reverse=True)
    assert scores.max() <= 1.0 + 1e-9


def test_equal_scores_are_ordered_by_section_number():
    twins = pd.DataFrame({"number": ["200", "100"], "title": ["Fan", "Fan"], "text": ["", ""]})
    assert VectorSearch(twins, StandInEmbedder()).search("fan")["number"].tolist() == ["100", "200"]


def test_saved_vectors_are_reused_instead_of_embedding_again(sections, tmp_path):
    embedder = StandInEmbedder()
    vectors = embedder.embed_documents(["a", "b", "c"])
    path = tmp_path / "embeddings.npz"
    save_embeddings(path, sections["section_id"].tolist(), vectors)

    embedder.documents_embedded = 0
    VectorSearch(sections, embedder, vectors=load_embeddings(path, sections["section_id"].tolist()))
    assert embedder.documents_embedded == 0


def test_vectors_built_from_other_sections_are_rejected(sections, tmp_path):
    path = tmp_path / "embeddings.npz"
    save_embeddings(path, ["something_else"] * 3, np.zeros((3, 64)))
    with pytest.raises(ValueError, match="Rebuild"):
        load_embeddings(path, sections["section_id"].tolist())


def test_wrong_number_of_vectors_is_rejected(sections):
    with pytest.raises(ValueError, match="2 vectors for 3 sections"):
        VectorSearch(sections, StandInEmbedder(), vectors=np.zeros((2, 64)))


def test_embeddings_file_name_is_safe_for_any_model_name():
    assert embeddings_path("BAAI/bge-small-en-v1.5").name == "embeddings_BAAI__bge-small-en-v1.5.npz"


def install_fake_sentence_transformers(monkeypatch, saved_on_this_machine: bool) -> list:
    """Replace sentence_transformers with a stand-in. Returns how each load was attempted."""
    loads = []

    class FakeSentenceTransformer:
        def __init__(self, model_name, local_files_only=False):
            loads.append("saved copy" if local_files_only else "download")
            if local_files_only and not saved_on_this_machine:
                raise OSError("not in the local cache")

    fake_module = SimpleNamespace(SentenceTransformer=FakeSentenceTransformer)
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    return loads


def test_saved_model_is_loaded_without_the_network(monkeypatch):
    loads = install_fake_sentence_transformers(monkeypatch, saved_on_this_machine=True)
    load_sentence_model("some/model")
    assert loads == ["saved copy"]


def test_model_is_downloaded_only_when_not_saved_yet(monkeypatch):
    loads = install_fake_sentence_transformers(monkeypatch, saved_on_this_machine=False)
    load_sentence_model("some/model")
    assert loads == ["saved copy", "download"]
