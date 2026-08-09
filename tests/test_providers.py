from cognitive_rag.config import Settings
from cognitive_rag.providers import create_chat_model, provider_catalog


def test_local_and_openai_compatible_factories_construct_without_network_calls() -> None:
    ollama = create_chat_model(Settings(llm_provider="ollama", llm_model="qwen2.5:7b-instruct"))
    compatible = create_chat_model(
        Settings(
            llm_provider="openai_compatible",
            llm_model="local-model",
            openai_base_url="http://localhost:1234/v1",
        )
    )

    assert type(ollama).__name__ == "ChatOllama"
    assert type(compatible).__name__ == "ChatOpenAI"


def test_provider_catalog_never_exposes_secrets() -> None:
    settings = Settings(openai_api_key="super-secret")
    catalog = {item["name"]: item for item in provider_catalog(settings)}

    assert catalog["openai"]["configured"] is True
    assert "super-secret" not in str(catalog)
