import os

from langchain.chat_models import init_chat_model


def get_llm():
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    return init_chat_model(os.getenv("LLM_MODEL", "claude-sonnet-5-5"),
                           model_provider="anthropic")