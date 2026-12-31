"""Unit tests for Settings validation in app/config.py."""

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_llm_provider_strips_spaces_and_lowercases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "  Gemini  ")

    cfg = Settings(_env_file=None)

    assert cfg.llm_provider == "gemini"


def test_llm_provider_unknown_value_fails_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
