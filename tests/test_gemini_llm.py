"""Tests for the Gemini wrapper, using a stand-in client so no request leaves the machine."""

from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors

from troubleshooter.answers import LLMUnavailable
from troubleshooter.gemini_llm import (
    DEFAULT_MODEL,
    GeminiLLM,
    http_options,
    load_gemini,
)


class FakeClient:
    """Looks like genai.Client: client.models.generate_content gives a reply or raises an error."""

    def __init__(self, reply="An answer [1].", error=None):
        self.models = self
        self.reply = reply
        self.error = error
        self.requests = []

    def generate_content(self, model, contents, config):
        self.requests.append((model, contents, config))
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.reply)


def gemini_with(**fake_args):
    return GeminiLLM("test-key", "gemini-test", client=FakeClient(**fake_args))


def test_reply_text_is_returned_and_the_request_is_complete():
    gemini = gemini_with(reply="Check the 12V supply [1].")
    reply = gemini.generate("Answer only from the sections.", "Pendant dark")
    assert reply == "Check the 12V supply [1]."
    model, contents, config = gemini._client.requests[0]
    assert model == "gemini-test"
    assert contents == "Pendant dark"
    assert config.system_instruction == "Answer only from the sections."
    assert gemini.name == "Gemini (gemini-test)"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (429, "free usage limit"),
        (400, "GEMINI_API_KEY"),
        (403, "GEMINI_API_KEY"),
        (404, "GEMINI_MODEL"),
        (503, "busy"),
    ],
)
def test_refusals_become_llm_unavailable_with_a_plain_reason(code, expected):
    gemini = gemini_with(error=errors.APIError(code, {"error": {"message": "refused"}}))
    with pytest.raises(LLMUnavailable, match=expected):
        gemini.generate("system", "prompt")


def test_busy_servers_are_retried_but_a_used_up_free_limit_is_not():
    retry = http_options().retry_options
    assert retry.attempts == 3
    assert 503 in retry.http_status_codes
    assert 429 not in retry.http_status_codes


def test_no_network_becomes_llm_unavailable():
    gemini = gemini_with(error=httpx2.ConnectError("no route to host"))
    with pytest.raises(LLMUnavailable, match="could not be reached"):
        gemini.generate("system", "prompt")


def test_empty_reply_becomes_llm_unavailable():
    with pytest.raises(LLMUnavailable, match="empty reply"):
        gemini_with(reply="").generate("system", "prompt")


def test_no_key_means_no_gemini(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert load_gemini(tmp_path / "missing.env") is None


def test_key_and_model_come_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=file-key\nGEMINI_MODEL=gemini-from-file\n", encoding="utf-8"
    )
    assert load_gemini(env_file).model == "gemini-from-file"


def test_default_model_is_used_when_none_is_set(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    assert load_gemini(tmp_path / "missing.env").model == DEFAULT_MODEL


def test_environment_variables_win_over_the_env_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "server-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-from-server")
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_MODEL=gemini-from-file\n", encoding="utf-8")
    assert load_gemini(env_file).model == "gemini-from-server"
