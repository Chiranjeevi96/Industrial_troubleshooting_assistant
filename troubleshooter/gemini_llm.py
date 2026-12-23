"""Gemini, behind the same LLM interface that the answer module uses.

The API key and the model name come from settings, never from the code: real environment
variables on a server, or the git-ignored .env file on a laptop.

Try it on one description with:  python -m troubleshooter.gemini_llm "your fault description"
"""

import os
import sys
from pathlib import Path

import httpx2
from dotenv import dotenv_values
from google import genai
from google.genai import errors, types

from troubleshooter.answers import LLMUnavailable

ENV_FILE = Path(__file__).parent.parent / ".env"
DEFAULT_MODEL = "gemini-3.5-flash-lite"

# How long to wait for an answer, so a weak signal never leaves the engineer waiting.
TIMEOUT_SECONDS = 20

# Gemini's "busy" and "server error" replies usually clear within seconds, so those are
# tried again. A used-up free limit (429) is not: retrying it would only waste requests.
RETRY_STATUS_CODES = [500, 502, 503, 504]
ATTEMPTS = 3


def http_options() -> types.HttpOptions:
    """Timeout and retry settings for every request to Gemini."""
    return types.HttpOptions(
        timeout=TIMEOUT_SECONDS * 1000,
        retry_options=types.HttpRetryOptions(
            attempts=ATTEMPTS, initial_delay=2.0, http_status_codes=RETRY_STATUS_CODES
        ),
    )


class GeminiLLM:
    """Writes text with a Gemini model. Every failure is reported as LLMUnavailable."""

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, client=None):
        self.model = model
        self.name = f"Gemini ({model})"
        # Created once and kept: a client that is thrown away closes its connection.
        self._client = client or genai.Client(api_key=api_key, http_options=http_options())

    def generate(self, system: str, prompt: str) -> str:
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(system_instruction=system),
            )
        except errors.APIError as error:  # Google answered, but refused the request
            raise LLMUnavailable(self._reason(error.code)) from error
        except httpx2.HTTPError as error:  # no network, or no reply in time
            message = "Gemini could not be reached (no network or no reply)."
            raise LLMUnavailable(message) from error
        if not response.text:
            raise LLMUnavailable("Gemini returned an empty reply.")
        return response.text

    def _reason(self, code: int) -> str:
        """A plain explanation of an error code from Gemini."""
        if code == 429:
            return "Gemini's free usage limit is reached for now. Try again later."
        if code in (400, 401, 403):
            return "Gemini refused the request. Check GEMINI_API_KEY in the .env file."
        if code == 404:
            return f"Gemini has no model called {self.model}. Check GEMINI_MODEL in the .env file."
        if code in RETRY_STATUS_CODES:
            return f"Gemini's servers are busy (error {code}). Try again in a minute."
        return f"Gemini returned error {code}."


def load_gemini(env_file: Path = ENV_FILE) -> GeminiLLM | None:
    """Gemini set up from the settings, or None when no API key is set.

    Real environment variables win over the .env file, as they would on a server.
    """
    settings = {**dotenv_values(env_file), **os.environ}
    api_key = (settings.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return None
    model = (settings.get("GEMINI_MODEL") or "").strip() or DEFAULT_MODEL
    return GeminiLLM(api_key, model)


def main() -> None:
    """Search the manual for one description and print Gemini's answer with its sources."""
    from troubleshooter.answers import answer_question
    from troubleshooter.hybrid_search import load_default_hybrid_search
    from troubleshooter.manual_store import SECTIONS_FILE, load_sections
    from troubleshooter.search import search_by_description

    description = " ".join(sys.argv[1:]) or (
        "Pendant went completely dark and the system halted, "
        "the pendant seems to have lost its power supply"
    )
    gemini = load_gemini()
    if gemini is None:
        print("No GEMINI_API_KEY found. Add it to the .env file (see .env.example).")
        return

    try:
        events = load_sections(SECTIONS_FILE).query("kind == 'event'").reset_index(drop=True)
        search = load_default_hybrid_search(events)
    except FileNotFoundError as missing:
        print(f"Missing {missing}. Run the build steps in the README first.")
        return
    sections = search_by_description(search, description, "ABB", "Industrial Robot")

    print(f"Description: {description}\n\nSections sent to {gemini.name}:")
    for number, section in enumerate(sections.itertuples(), start=1):
        print(f"  [{number}] {section.number}: {section.title} (page {section.page})")

    try:
        answer = answer_question(gemini, sections, description)
    except LLMUnavailable as error:
        print(f"\nNo answer: {error}")
        return
    print("\nAnswer:\n" + (answer.text or "None of the sections matches this description."))
    print(f"\nCited sections: {list(answer.cited)}. Citations checked: {answer.checked}")


if __name__ == "__main__":
    main()
