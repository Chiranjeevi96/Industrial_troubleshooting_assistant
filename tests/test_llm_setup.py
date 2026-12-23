"""Tests for choosing which models may write answers."""

import pytest

from troubleshooter.llm_setup import load_llm


@pytest.fixture
def env_with_key(tmp_path, monkeypatch):
    """A .env file with a Gemini key, and no key in the real environment."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=test-key\n", encoding="utf-8")
    return env_file


def test_gemini_is_used_when_online_is_allowed(env_with_key):
    llm = load_llm(allow_online=True, env_file=env_with_key)
    assert llm is not None
    assert llm.name.startswith("Gemini")


def test_no_online_model_when_online_is_not_allowed(env_with_key):
    assert load_llm(allow_online=False, env_file=env_with_key) is None


def test_no_model_without_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert load_llm(allow_online=True, env_file=tmp_path / "missing.env") is None
