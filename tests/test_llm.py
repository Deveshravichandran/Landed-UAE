"""Unit tests for the LLM factory in app/agent/llm.py (no network calls)."""

import pytest
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from app.agent.llm import get_llm
from app.config import settings


def test_get_llm_returns_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "google_api_key", "fake-test-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini-2.5-flash")

    llm = get_llm()

    assert isinstance(llm, ChatGoogleGenerativeAI)
    assert llm.model == "gemini-2.5-flash"
    assert llm.temperature == 0.2


def test_get_llm_returns_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "google_api_key", "")
    monkeypatch.setattr(settings, "gemini_model", "")
    monkeypatch.setattr(settings, "ollama_base_url", "http://localhost:11434")
    monkeypatch.setattr(settings, "ollama_model", "llama3.1")

    llm = get_llm()

    assert isinstance(llm, ChatOllama)
    assert llm.model == "llama3.1"
    assert llm.base_url == "http://localhost:11434"
    assert llm.temperature == 0.2


@pytest.mark.parametrize("bad_key", ["", "   "])
def test_get_llm_gemini_missing_api_key_raises(
    monkeypatch: pytest.MonkeyPatch, bad_key: str
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "google_api_key", bad_key)
    monkeypatch.setattr(settings, "gemini_model", "gemini-2.5-flash")

    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        get_llm()


@pytest.mark.parametrize("bad_model", ["", "   "])
def test_get_llm_gemini_missing_model_raises(
    monkeypatch: pytest.MonkeyPatch, bad_model: str
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "google_api_key", "fake-test-key")
    monkeypatch.setattr(settings, "gemini_model", bad_model)

    with pytest.raises(ValueError, match="GEMINI_MODEL"):
        get_llm()


def test_get_llm_unknown_provider_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "openai")

    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        get_llm()


def test_get_llm_error_does_not_leak_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "google_api_key", "fake-test-key")
    monkeypatch.setattr(settings, "gemini_model", "")

    with pytest.raises(ValueError) as exc_info:
        get_llm()

    assert "GEMINI_MODEL" in str(exc_info.value)
    assert "fake-test-key" not in str(exc_info.value)


def test_get_llm_provider_ignores_case_and_spaces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_provider", "  Gemini  ")
    monkeypatch.setattr(settings, "google_api_key", "fake-test-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini-2.5-flash")

    llm = get_llm()

    assert isinstance(llm, ChatGoogleGenerativeAI)
