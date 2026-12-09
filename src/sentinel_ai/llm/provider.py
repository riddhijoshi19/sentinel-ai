from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from sentinel_ai.core.config import Settings


def create_chat_model(
    settings: Settings,
) -> BaseChatModel:
    if settings.llm_api_key is None or not settings.llm_api_key.get_secret_value():
        raise RuntimeError("SENTINEL_LLM_API_KEY is not configured.")

    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        timeout=settings.request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
