"""Measure how well a search finds the right event for each test question.

Run from the project folder with:  python -m troubleshooter.evaluation
"""

from collections.abc import Callable
from pathlib import Path

import pandas as pd

QUESTIONS_FILE = Path(__file__).parent.parent / "evaluation" / "test_questions.csv"
QUESTION_COLUMNS = ["question_id", "fault_description", "expected_code", "also_accepted"]
CUTOFFS = (1, 3, 5)


def load_test_questions(path: Path = QUESTIONS_FILE) -> pd.DataFrame:
    """Read the test questions, all as text, with stray spaces removed."""
    questions = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [col for col in QUESTION_COLUMNS if col not in questions.columns]
    if missing:
        raise ValueError(f"Missing column(s) in {path}: {', '.join(missing)}")
    return questions[QUESTION_COLUMNS].apply(lambda column: column.str.strip())


def accepted_codes(expected_code: str, also_accepted: str) -> set[str]:
    """All codes that count as a correct answer: the expected one plus any alternatives."""
    return {expected_code, *also_accepted.split()}


def first_correct_rank(found_codes: list[str], correct: set[str]) -> int | None:
    """Position (1 = top) of the first correct code in the results, or None if absent."""
    for rank, code in enumerate(found_codes, start=1):
        if code in correct:
            return rank
    return None


def evaluate(
    search: Callable[[str], list[str]], questions: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Run every question through a search and score the results.

    search takes a fault description and returns event codes, best first.
    Returns one row per question and a summary: hit@k is the share of
    questions with a correct code in the top k results, and MRR (mean
    reciprocal rank) averages 1/rank of the first correct code (0 if none).
    """
    rows = []
    for q in questions.itertuples():
        found = search(q.fault_description)
        rank = first_correct_rank(found, accepted_codes(q.expected_code, q.also_accepted))
        rows.append({"question_id": q.question_id, "expected_code": q.expected_code,
                     "rank": rank, "top_3": " ".join(found[:3])})
    results = pd.DataFrame(rows).astype({"rank": "Int64"})  # Int64 allows "missing" (<NA>)

    ranks = results["rank"]
    summary = {f"hit@{k}": float(ranks.le(k).fillna(False).mean()) for k in CUTOFFS}
    summary["MRR"] = float((1 / ranks).fillna(0).mean())
    return results, summary


def format_summary(name: str, summary: dict[str, float]) -> str:
    """One line such as "Keyword search: hit@1 43%, hit@3 57%, hit@5 63%, MRR 0.50"."""
    parts = [f"{key} {value:.2f}" if key == "MRR" else f"{key} {value:.0%}"
             for key, value in summary.items()]
    return f"{name}: " + ", ".join(parts)


def main() -> None:
    from troubleshooter.hybrid_search import HybridSearch
    from troubleshooter.keyword_search import KeywordSearch
    from troubleshooter.manual_store import SECTIONS_FILE, load_sections
    from troubleshooter.vector_search import (
        MODELS_TO_COMPARE,
        Embedder,
        VectorSearch,
        embeddings_path,
        load_embeddings,
    )

    events = load_sections(SECTIONS_FILE).query("kind == 'event'").reset_index(drop=True)
    questions = load_test_questions()

    keyword = KeywordSearch(events)
    searches = {"keyword": ("Keyword search (BM25)", keyword.search)}
    for model_name in MODELS_TO_COMPARE:
        path = embeddings_path(model_name)
        if not path.exists():
            print(f"Skipping {model_name}: build it with "
                  f"python -m troubleshooter.vector_search {model_name}")
            continue
        vectors = load_embeddings(path, events["section_id"].tolist())
        vector = VectorSearch(events, Embedder(model_name), vectors=vectors)
        short_name = model_name.split("/")[-1]
        searches[short_name] = (f"Vector search ({model_name})", vector.search)
        searches[f"hybrid+{short_name}"] = (
            f"Hybrid search (BM25 + {model_name})", HybridSearch(keyword, vector).search
        )

    ranks = questions[["question_id", "expected_code"]].copy()
    summaries = []
    for column, (name, search) in searches.items():
        results, summary = evaluate(codes_found_by(search), questions)
        ranks[column] = results["rank"]
        summaries.append(format_summary(name, summary))

    print(ranks.to_string(index=False))
    print("\n" + "\n".join(summaries))


def codes_found_by(search, k: int = max(CUTOFFS)) -> Callable[[str], list[str]]:
    """Wrap a search that returns sections into one that returns just their codes."""
    return lambda text: search(text, k=k)["number"].tolist()


if __name__ == "__main__":
    main()
