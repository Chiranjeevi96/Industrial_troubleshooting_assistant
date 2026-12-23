"""Write a short answer to a fault from the manual sections the search found.

A large language model (LLM) writes the answer, but only from the sections it is given.
Every statement must cite one of them by number, so the engineer can open the page and check.
The page numbers shown to the engineer come from our own data, never from the model.
"""

import re
from dataclasses import dataclass
from typing import Protocol

import pandas as pd

# What the model must reply when none of the sections fits the problem.
NO_MATCH = "NO_MATCH"

SYSTEM_INSTRUCTION = f"""You help maintenance engineers troubleshoot industrial equipment.
Answer only from the numbered manual sections in the message. Do not use any other knowledge.
After every statement, cite the section it comes from in square brackets, for example [1] or [2].
If none of the sections describes the engineer's problem, reply with exactly {NO_MATCH}
and nothing else.
Keep the answer short: the most likely cause, then what to check and what to do as numbered steps.
Never add error codes, values or steps that are not in the sections."""

# A citation such as [2] or [1, 3].
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


class LLMUnavailable(RuntimeError):
    """The model could not answer: no key, no network, or the free limit is used up."""


class LLM(Protocol):
    """Anything that can write text from an instruction and a message, such as GeminiLLM."""

    name: str

    def generate(self, system: str, prompt: str) -> str:
        """Return the model's reply. Raise LLMUnavailable if the model cannot be reached."""
        ...


class FallbackLLM:
    """Asks each model in turn and uses the first one that answers.

    The order is the order of preference, for example an online model first and a model
    on the laptop after it. After an answer, name is the name of the model that gave it.
    """

    def __init__(self, llms: list[LLM]):
        if not llms:
            raise ValueError("FallbackLLM needs at least one model.")
        self._llms = list(llms)
        self.name = " or ".join(llm.name for llm in self._llms)

    def generate(self, system: str, prompt: str) -> str:
        reasons = []
        for llm in self._llms:
            try:
                reply = llm.generate(system, prompt)
            except LLMUnavailable as error:
                reasons.append(str(error))
                continue
            self.name = llm.name
            return reply
        raise LLMUnavailable(" ".join(reasons))


@dataclass(frozen=True)
class Answer:
    """The model's reply, with the result of checking its citations."""

    text: str
    model: str
    found: bool  # False when the model said none of the sections fits
    cited: tuple[int, ...] = ()  # section numbers cited, in order of first use
    unknown: tuple[int, ...] = ()  # cited numbers that match no section we gave

    @property
    def checked(self) -> bool:
        """True when the answer cites at least one section and only sections it was given."""
        return self.found and bool(self.cited) and not self.unknown


def build_prompt(sections: pd.DataFrame, description: str = "", error_code: str = "") -> str:
    """The message for the model: the engineer's problem, then the sections numbered from 1."""
    if not description.strip() and not error_code.strip():
        raise ValueError("Need a fault description or an error code to ask about.")

    lines = ["The engineer's problem:"]
    if error_code.strip():
        lines.append(f"Error code shown by the controller: {error_code.strip()}")
    if description.strip():
        lines.append(f"Description: {description.strip()}")
    lines += ["", "Manual sections:"]
    for number, section in enumerate(sections.itertuples(), start=1):
        lines += ["", f"[{number}] {section.number}: {section.title}", section.text]
    return "\n".join(lines)


def find_citations(text: str) -> tuple[int, ...]:
    """Section numbers cited in the text, in order of first use, without repeats."""
    numbers = []
    for group in CITATION.findall(text):
        for number in group.split(","):
            if int(number) not in numbers:
                numbers.append(int(number))
    return tuple(numbers)


def answer_question(
    llm: LLM, sections: pd.DataFrame, description: str = "", error_code: str = ""
) -> Answer:
    """Ask the model about the problem, using only these sections, and check its citations.

    With no sections there is nothing to answer from, so the model is not called.
    LLMUnavailable from the model is passed on to the caller.
    """
    if sections.empty:
        return Answer(text="", model=llm.name, found=False)

    prompt = build_prompt(sections, description, error_code)
    reply = llm.generate(SYSTEM_INSTRUCTION, prompt).strip()
    if reply.upper().startswith(NO_MATCH):
        return Answer(text="", model=llm.name, found=False)

    cited = find_citations(reply)
    unknown = tuple(n for n in cited if not 1 <= n <= len(sections))
    return Answer(text=reply, model=llm.name, found=True, cited=cited, unknown=unknown)
