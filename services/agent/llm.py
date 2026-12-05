import os
from langchain.chat_models import init_chat_model


def get_llm():
    provider = os.getenv("LLM_PROVIDER", "anthropic")
    model = os.getenv("LLM_MODEL", "claude-sonnet-5-5")

    if provider == "anthropic":
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set")
        return init_chat_model(model, model_provider="anthropic")

    if provider == "bedrock":  # needs: pip install langchain-aws
        return init_chat_model(model, model_provider="bedrock_converse",
                               region_name=os.environ["AWS_REGION"])

    raise ValueError(f"Unknown LLM_PROVIDER: {provider}")