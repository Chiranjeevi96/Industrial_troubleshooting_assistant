"""Check the AI answers on the test questions.

For each question the search finds the top 3 sections and the model answers only from them.
Two things are measured:
- when the right section was among the 3, does the answer cite it?
- when it was not, does the model say nothing matches, instead of answering anyway?

Run from the project folder with:  python -m troubleshooter.answer_evaluation [questions]
Each question is one request to the model, so this uses free quota. The run stops at the
first request the model cannot answer (for example when the free limit is reached) and
reports the questions done so far.
"""

import sys
import time
from collections.abc import Callable

import pandas as pd

from troubleshooter.answers import LLM, Answer, LLMUnavailable, answer_question
from troubleshooter.evaluation import (
    QUESTIONS_FILE,
    accepted_codes,
    load_test_questions,
)

RESULTS_FILE = QUESTIONS_FILE.parent / "answer_results.csv"

# Same number of sections as the app gives the model.
SECTIONS_PER_ANSWER = 3

# Wait between requests, to stay under the free tier's requests-per-minute limit.
PAUSE_SECONDS = 5

# What the answer did, best first.
OUTCOMES = {
    "right": "cited the right section",
    "no match": "said nothing matches",
    "wrong": "cited only other sections",
    "unchecked": "failed the citation check",
}


def judge(answer: Answer, sections: pd.DataFrame, correct: set[str]) -> str:
    """Which of the OUTCOMES this answer is."""
    if not answer.found:
        return "no match"
    if not answer.checked:
        return "unchecked"
    cited_codes = {sections.iloc[n - 1]["number"] for n in answer.cited}
    return "right" if cited_codes & correct else "wrong"


def evaluate_answers(
    llm: LLM,
    find_sections: Callable[[str], pd.DataFrame],
    questions: pd.DataFrame,
    pause_seconds: float = 0,
) -> tuple[pd.DataFrame, str]:
    """Answer each question and judge the answer.

    find_sections takes a fault description and returns the sections to answer from.
    Returns one row per question answered, and the reason the run stopped early ("" if not).
    """
    rows = []
    for position, q in enumerate(questions.itertuples()):
        if position and pause_seconds:
            time.sleep(pause_seconds)
        sections = find_sections(q.fault_description)
        correct = accepted_codes(q.expected_code, q.also_accepted)
        try:
            answer = answer_question(llm, sections, q.fault_description)
        except LLMUnavailable as error:
            return pd.DataFrame(rows), f"Stopped at {q.question_id}: {error}"
        rows.append({
            "question_id": q.question_id,
            "expected_code": q.expected_code,
            "sections_sent": " ".join(sections["number"]),
            "right_section_sent": bool(set(sections["number"]) & correct),
            "outcome": judge(answer, sections, correct),
            "cited_codes": " ".join(
                sections.iloc[n - 1]["number"] for n in answer.cited if 1 <= n <= len(sections)
            ),
            "model": answer.model,
        })
    return pd.DataFrame(rows), ""


def format_report(results: pd.DataFrame) -> str:
    """How the answers turned out, split by whether the search found the right section."""
    lines = [f"Answers checked: {len(results)}"]
    groups = [
        (True, "The search found the right section for {n} questions. The answer:"),
        (False, "The search missed the right section for {n} questions. The answer:"),
    ]
    for sent, heading in groups:
        group = results[results["right_section_sent"] == sent]
        lines += ["", heading.format(n=len(group))]
        for outcome, meaning in OUTCOMES.items():
            count = int((group["outcome"] == outcome).sum())
            share = f" ({count / len(group):.0%})" if len(group) else ""
            lines.append(f"  {meaning:<28}{count:>3}{share}")
    return "\n".join(lines)


def main() -> None:
    from troubleshooter.gemini_llm import load_gemini
    from troubleshooter.hybrid_search import load_default_hybrid_search
    from troubleshooter.manual_store import SECTIONS_FILE, load_sections
    from troubleshooter.search import search_by_description

    llm = load_gemini()
    if llm is None:
        print("No GEMINI_API_KEY found. Add it to the .env file (see .env.example).")
        return
    questions = load_test_questions()
    if len(sys.argv) > 1:
        questions = questions.head(int(sys.argv[1]))

    events = load_sections(SECTIONS_FILE).query("kind == 'event'").reset_index(drop=True)
    search = load_default_hybrid_search(events)

    def find_sections(description: str) -> pd.DataFrame:
        return search_by_description(
            search, description, "ABB", "Industrial Robot", k=SECTIONS_PER_ANSWER
        )

    print(f"Asking {llm.name} {len(questions)} questions, "
          f"{PAUSE_SECONDS} s apart (about {len(questions) * PAUSE_SECONDS // 60 + 1} min)...")
    results, stopped = evaluate_answers(llm, find_sections, questions, PAUSE_SECONDS)
    if stopped:
        print(stopped)
    if results.empty:
        return
    results.to_csv(RESULTS_FILE, index=False)
    print(results.drop(columns="model").to_string(index=False))
    print("\n" + format_report(results))
    print(f"\nSaved to {RESULTS_FILE}")


if __name__ == "__main__":
    main()
