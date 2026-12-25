"""LangChain chat model factory for OpenRouter and Groq."""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel

from tutor.config import get_settings


class LLMConfigurationError(RuntimeError):
    """Raised when no LLM provider API key is configured."""


def create_chat_model(
    temperature: float = 0.7,
    max_tokens: int | None = None,
    streaming: bool = True,
) -> BaseChatModel:
    """Create a configured LangChain chat model (respecting LLM_PROVIDER preference)."""
    cfg = get_settings()
    tokens = max_tokens or cfg.CHAT_MAX_OUTPUT_TOKENS
    provider = cfg.active_llm_provider()

    if provider == "openrouter":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=cfg.OPENROUTER_MODEL,
            api_key=cfg.OPENROUTER_API_KEY.strip(),
            base_url="https://openrouter.ai/api/v1",
            temperature=temperature,
            max_tokens=tokens,
            streaming=streaming,
            timeout=60.0,
        )

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=cfg.GROQ_MODEL,
            api_key=cfg.GROQ_API_KEY.strip(),
            temperature=temperature,
            max_tokens=tokens,
            streaming=streaming,
            timeout=60.0,
        )

    raise LLMConfigurationError(
        "No LLM API key is configured for the selected provider. "
        "Add OPENROUTER_API_KEY or GROQ_API_KEY in Settings or .env."
    )
