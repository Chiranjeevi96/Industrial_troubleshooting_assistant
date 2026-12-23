"""Tests for building the question for the model and checking its answer."""

import pandas as pd
import pytest

from troubleshooter.answers import (
    NO_MATCH,
    SYSTEM_INSTRUCTION,
    FallbackLLM,
    LLMUnavailable,
    answer_question,
    build_prompt,
    find_citations,
)


@pytest.fixture
def sections():
    """Three manual sections, as the search returns them."""
    return pd.DataFrame(
        {
            "number": ["37206", "20224", "20203"],
            "title": [
                "Power fault: 12V TPU supply",
                "Enabling Device conflict",
                "Enabling Device open",
            ],
            "page": ["164", "131", "128"],
            "text": [
                "Check power supply.",
                "Release the enabling device.",
                "Close the enabling device.",
            ],
        }
    )


class FakeLLM:
    """A stand-in model that gives the same reply, or the same error, and remembers its calls."""

    def __init__(self, reply: str = "", name: str = "fake-model", error: str = ""):
        self.reply = reply
        self.name = name
        self.error = error
        self.calls = []

    def generate(self, system, prompt):
        self.calls.append((system, prompt))
        if self.error:
            raise LLMUnavailable(self.error)
        return self.reply


def test_prompt_numbers_the_sections_and_includes_the_problem(sections):
    prompt = build_prompt(sections, description="Pendant went dark", error_code=" 37206 ")
    assert "Error code shown by the controller: 37206" in prompt
    assert "Description: Pendant went dark" in prompt
    assert "[1] 37206: Power fault: 12V TPU supply" in prompt
    assert "[3] 20203: Enabling Device open" in prompt
    assert "Close the enabling device." in prompt


def test_prompt_needs_a_description_or_a_code(sections):
    with pytest.raises(ValueError):
        build_prompt(sections, description="  ", error_code="")


def test_citations_are_found_in_order_without_repeats():
    text = "Check the cable [2]. Then the fuse [1, 3]. Cable again [2]."
    assert find_citations(text) == (2, 1, 3)
    assert find_citations("Back-to-back sources [1][2]") == (1, 2)
    assert find_citations("No sources here, only [a] and (1).") == ()


def test_answer_from_the_sections_is_checked(sections):
    llm = FakeLLM("The 12V pendant supply failed [1].\n1. Check cables and connections [1].")
    answer = answer_question(llm, sections, description="Pendant went dark")
    assert answer.found and answer.checked
    assert answer.cited == (1,)
    assert answer.model == "fake-model"
    system, prompt = llm.calls[0]
    assert system == SYSTEM_INSTRUCTION
    assert "[1] 37206" in prompt


def test_no_match_reply_means_nothing_found(sections):
    answer = answer_question(FakeLLM(f" {NO_MATCH} "), sections, description="Gripper drops parts")
    assert not answer.found
    assert not answer.checked
    assert answer.text == ""


def test_citing_a_section_that_was_not_given_fails_the_check(sections):
    llm = FakeLLM("Replace the drive unit [4]. Check power [1].")
    answer = answer_question(llm, sections, "Dark pendant")
    assert answer.found
    assert answer.unknown == (4,)
    assert not answer.checked


def test_an_answer_without_citations_fails_the_check(sections):
    answer = answer_question(FakeLLM("Probably a loose cable."), sections, "Dark pendant")
    assert answer.found
    assert not answer.checked


def test_model_is_not_asked_without_sections(sections):
    llm = FakeLLM("anything")
    answer = answer_question(llm, sections.iloc[0:0], description="Pendant went dark")
    assert not answer.found
    assert llm.calls == []


def test_fallback_uses_the_first_model_that_answers():
    first = FakeLLM("From the first [1].", name="online")
    second = FakeLLM("From the second [1].", name="laptop")
    fallback = FallbackLLM([first, second])
    assert fallback.generate("system", "prompt") == "From the first [1]."
    assert fallback.name == "online"
    assert second.calls == []


def test_fallback_moves_on_when_a_model_is_unavailable():
    first = FakeLLM(name="online", error="No network.")
    second = FakeLLM("From the laptop [1].", name="laptop")
    fallback = FallbackLLM([first, second])
    assert fallback.generate("system", "prompt") == "From the laptop [1]."
    assert fallback.name == "laptop"


def test_fallback_reports_every_reason_when_no_model_answers():
    fallback = FallbackLLM(
        [FakeLLM(name="online", error="No network."), FakeLLM(name="laptop", error="Not set up.")]
    )
    with pytest.raises(LLMUnavailable, match="No network. Not set up."):
        fallback.generate("system", "prompt")


def test_fallback_needs_at_least_one_model():
    with pytest.raises(ValueError):
        FallbackLLM([])


def test_answer_records_the_model_that_actually_answered(sections):
    fallback = FallbackLLM(
        [FakeLLM(name="online", error="No network."), FakeLLM("Check power [1].", name="laptop")]
    )
    answer = answer_question(fallback, sections, description="Pendant went dark")
    assert answer.model == "laptop"
    assert answer.checked
