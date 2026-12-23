"""Meaning-based (vector) search: find sections whose embeddings are closest to the question's.

Build the embeddings once from the project folder with:
    python -m troubleshooter.vector_search                      (default model)
    python -m troubleshooter.vector_search <hugging-face-model>
"""

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from troubleshooter.keyword_search import section_texts
from troubleshooter.manual_store import DATA_FOLDER, SECTIONS_FILE, load_sections

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
MODELS_TO_COMPARE = (DEFAULT_MODEL, "sentence-transformers/all-MiniLM-L6-v2")

# Some models are trained to expect this instruction in front of a search question.
QUERY_PREFIXES = {
    "BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: ",
}


def load_sentence_model(model_name: str):
    """Load a sentence-transformers model, from the copy saved on this machine if there is one.

    With the saved copy no network is needed, so the search works at a site without internet.
    Only the very first load, before any copy is saved, downloads the model.
    """
    # Imported here because loading PyTorch takes several seconds and the
    # rest of the package (and its tests) should not have to wait for it.
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(model_name, local_files_only=True)
    except (OSError, ValueError):  # not saved on this machine yet
        # The normal load downloads it, or raises the real problem if that fails too.
        return SentenceTransformer(model_name)


class Embedder:
    """Turns texts into vectors of length 1 with a sentence-transformers model."""

    def __init__(self, model_name: str = DEFAULT_MODEL):
        self.model_name = model_name
        self._model = load_sentence_model(model_name)
        self._query_prefix = QUERY_PREFIXES.get(model_name, "")

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self._model.encode(texts, normalize_embeddings=True, show_progress_bar=True)

    def embed_query(self, text: str) -> np.ndarray:
        return self._model.encode([self._query_prefix + text], normalize_embeddings=True)[0]


def embeddings_path(model_name: str) -> Path:
    """Where a model's section embeddings are saved, e.g. embeddings_BAAI__bge-small-en-v1.5.npz."""
    return DATA_FOLDER / "processed" / f"embeddings_{model_name.replace('/', '__')}.npz"


def save_embeddings(path: Path, section_ids: list[str], vectors: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, section_ids=np.array(section_ids), vectors=vectors.astype(np.float32))


def load_embeddings(path: Path, section_ids: list[str]) -> np.ndarray:
    """Load saved vectors, checking they belong to exactly these sections in this order."""
    with np.load(path, allow_pickle=False) as saved:
        if saved["section_ids"].tolist() != list(section_ids):
            raise ValueError(
                f"{path.name} was built from different sections. Rebuild it with: "
                "python -m troubleshooter.vector_search"
            )
        return saved["vectors"]


class VectorSearch:
    """Ranks sections by cosine similarity between their embeddings and the question's."""

    def __init__(self, sections: pd.DataFrame, embedder, vectors: np.ndarray | None = None):
        self.sections = sections.reset_index(drop=True)
        self._numbers = self.sections["number"].to_numpy()
        self._embedder = embedder
        if vectors is None:
            vectors = embedder.embed_documents(section_texts(self.sections))
        if len(vectors) != len(self.sections):
            raise ValueError(f"{len(vectors)} vectors for {len(self.sections)} sections")
        self._vectors = vectors

    def search(self, query: str, k: int = 5) -> pd.DataFrame:
        """Return the k closest sections, best first, with a "score" column (cosine similarity)."""
        # All vectors have length 1, so a dot product is the cosine of the angle between them.
        scores = self._vectors @ self._embedder.embed_query(query)
        best_first = np.lexsort((self._numbers, -scores))[:k]
        return self.sections.iloc[best_first].reset_index(drop=True).assign(score=scores[best_first])


def main() -> None:
    model_name = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    events = load_sections(SECTIONS_FILE).query("kind == 'event'").reset_index(drop=True)

    started = time.perf_counter()
    vectors = Embedder(model_name).embed_documents(section_texts(events))
    path = embeddings_path(model_name)
    save_embeddings(path, events["section_id"].tolist(), vectors)
    print(f"Embedded {len(events)} event sections with {model_name} "
          f"({vectors.shape[1]} numbers each) in {time.perf_counter() - started:.0f} s")
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
