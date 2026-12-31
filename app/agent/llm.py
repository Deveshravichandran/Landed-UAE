"""Builds the chat model from settings: Gemini (deployed) or Ollama (local).

The rest of the app calls get_llm() and works with any BaseChatModel,
so switching providers only requires changing .env.
"""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from app.config import settings

# Low temperature keeps replies steady and consistent (the LLM never does maths).
DEFAULT_TEMPERATURE = 0.2


def get_llm() -> BaseChatModel:
    """Return the configured LangChain chat model (Gemini or Ollama)."""
    provider = settings.llm_provider.strip().lower()

    if provider == "gemini":
        api_key = settings.google_api_key.strip()
        model = settings.gemini_model.strip()

        if not api_key:
            raise ValueError(
                "Missing GOOGLE_API_KEY in .env (required when LLM_PROVIDER=gemini)."
            )
        if not model:
            raise ValueError(
                "Missing GEMINI_MODEL in .env (required when LLM_PROVIDER=gemini)."
            )

        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=api_key,
            temperature=DEFAULT_TEMPERATURE,
        )

    if provider == "ollama":
        return ChatOllama(
            model=settings.ollama_model.strip(),
            base_url=settings.ollama_base_url.strip(),
            temperature=DEFAULT_TEMPERATURE,
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER {settings.llm_provider!r} in .env. "
        "Expected 'gemini' or 'ollama'."
    )
