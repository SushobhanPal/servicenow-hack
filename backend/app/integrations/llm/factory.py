from app.core.config import get_settings
from app.integrations.llm.base import BaseLLMProvider
from app.integrations.llm.http_provider import HTTPExternalLLMProvider
from app.integrations.llm.mock_provider import MockLLMProvider


def _build_provider(provider_key: str) -> BaseLLMProvider | None:
    settings = get_settings()
    key = provider_key.strip().lower()
    if key == "groq" and settings.GROQ_API_KEY.strip():
        return HTTPExternalLLMProvider(
            provider_name="groq",
            base_url=settings.GROQ_BASE_URL,
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    if key == "openai" and settings.OPENAI_API_KEY.strip():
        return HTTPExternalLLMProvider(
            provider_name="openai",
            base_url=settings.OPENAI_BASE_URL,
            api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    if key == "http" and settings.LLM_API_BASE_URL.strip() and settings.LLM_API_KEY.strip():
        return HTTPExternalLLMProvider(provider_name="http_external")
    if key == "mock":
        return MockLLMProvider()
    return None


def get_chat_llm_provider() -> BaseLLMProvider:
    """Resolve the LLM provider for the empathetic student intake chatbot (Groq -> OpenAI -> Mock)."""
    settings = get_settings()
    for candidate in (settings.CHAT_LLM_PROVIDER, "groq", "openai", settings.LLM_PROVIDER, "mock"):
        provider = _build_provider(candidate)
        if provider is not None:
            return provider
    return MockLLMProvider()


def get_agent_llm_provider() -> BaseLLMProvider:
    """Resolve the LLM provider for the Triage & Workflow Agent (OpenAI -> Groq -> Mock)."""
    settings = get_settings()
    for candidate in (settings.AGENT_LLM_PROVIDER, "openai", "groq", settings.LLM_PROVIDER, "mock"):
        provider = _build_provider(candidate)
        if provider is not None:
            return provider
    return MockLLMProvider()


def get_llm_provider() -> BaseLLMProvider:
    """Backwards-compatible alias returning the Triage & Workflow Agent provider."""
    return get_agent_llm_provider()
