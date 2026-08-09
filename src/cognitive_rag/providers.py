"""Lazy factories for local and hosted LangChain model integrations.

Imports are deliberately delayed until the selected provider is used. A local
Ollama deployment therefore does not require cloud SDKs, and an OpenAI-only
installation does not pull in PyTorch.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cognitive_rag.config import LLMProvider, Settings
from cognitive_rag.exceptions import ConfigurationError, OptionalDependencyError


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    name: str
    category: str
    required_extra: str
    detail: str
    required_setting: str | None = None


PROVIDERS: tuple[ProviderDescriptor, ...] = (
    ProviderDescriptor("ollama", "local", "ollama", "Ollama models running on your machine."),
    ProviderDescriptor(
        "openai_compatible",
        "local / gateway",
        "openai",
        "LM Studio, vLLM, llama.cpp server, LocalAI, OpenRouter, or any "
        "OpenAI-compatible endpoint.",
        "openai_base_url",
    ),
    ProviderDescriptor(
        "huggingface_local", "local", "local-hf", "Transformers model loaded in-process."
    ),
    ProviderDescriptor(
        "openai", "hosted API", "openai", "OpenAI Chat Completions API.", "openai_api_key"
    ),
    ProviderDescriptor(
        "azure_openai", "hosted API", "openai", "Azure OpenAI deployment.", "azure_openai_endpoint"
    ),
    ProviderDescriptor(
        "anthropic", "hosted API", "anthropic", "Anthropic Claude API.", "anthropic_api_key"
    ),
    ProviderDescriptor("google", "hosted API", "google", "Google Gemini API.", "google_api_key"),
    ProviderDescriptor(
        "groq", "hosted API", "groq", "Groq low-latency inference API.", "groq_api_key"
    ),
    ProviderDescriptor("mistral", "hosted API", "mistral", "Mistral AI API.", "mistral_api_key"),
)


def _optional_import(module: str, symbol: str, extra: str) -> Any:
    try:
        imported = __import__(module, fromlist=[symbol])
        return getattr(imported, symbol)
    except (ImportError, AttributeError) as exc:
        raise OptionalDependencyError(
            f"Provider integration is not installed. Run: pip install '.[{extra}]'"
        ) from exc


def _required_secret(settings: Settings, setting_name: str, provider: str) -> str:
    value = settings.secret_value(setting_name)
    if not value:
        env_name = f"COGNITIVE_RAG_{setting_name.upper()}"
        raise ConfigurationError(f"{provider} requires {env_name} to be configured.")
    return value


def _resolved_provider(provider: LLMProvider | None, settings: Settings) -> LLMProvider:
    return provider or settings.llm_provider


def create_chat_model(
    settings: Settings,
    *,
    provider: LLMProvider | None = None,
    model: str | None = None,
) -> Any:
    """Build a LangChain chat runnable for the selected provider.

    ``openai_compatible`` intentionally uses ``ChatOpenAI``: this single adapter
    covers popular local runtimes and gateways without a bespoke integration per
    runtime. Provider credentials remain server-side in environment variables.
    """

    selected = _resolved_provider(provider, settings)
    selected_model = (model or settings.llm_model).strip()
    if not selected_model:
        raise ConfigurationError("A non-empty LLM model name is required.")

    if selected == "ollama":
        ChatOllama = _optional_import("langchain_ollama", "ChatOllama", "ollama")
        return ChatOllama(
            model=selected_model,
            base_url=settings.ollama_base_url,
            temperature=settings.llm_temperature,
            num_predict=settings.llm_max_tokens,
        )

    if selected in {"openai", "openai_compatible"}:
        ChatOpenAI = _optional_import("langchain_openai", "ChatOpenAI", "openai")
        if selected == "openai":
            api_key = _required_secret(settings, "openai_api_key", "OpenAI")
            base_url = settings.openai_base_url
        else:
            if not settings.openai_base_url:
                raise ConfigurationError(
                    "openai_compatible requires COGNITIVE_RAG_OPENAI_BASE_URL "
                    "(for example http://localhost:1234/v1)."
                )
            api_key = settings.secret_value("openai_api_key") or "not-needed"
            base_url = settings.openai_base_url
        return ChatOpenAI(
            model=selected_model,
            api_key=api_key,
            base_url=base_url,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    if selected == "azure_openai":
        AzureChatOpenAI = _optional_import("langchain_openai", "AzureChatOpenAI", "openai")
        api_key = _required_secret(settings, "azure_openai_api_key", "Azure OpenAI")
        if not settings.azure_openai_endpoint:
            raise ConfigurationError("Azure OpenAI requires COGNITIVE_RAG_AZURE_OPENAI_ENDPOINT.")
        return AzureChatOpenAI(
            azure_deployment=selected_model,
            azure_endpoint=settings.azure_openai_endpoint,
            api_version=settings.azure_openai_api_version,
            api_key=api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    if selected == "anthropic":
        ChatAnthropic = _optional_import("langchain_anthropic", "ChatAnthropic", "anthropic")
        return ChatAnthropic(
            model=selected_model,
            api_key=_required_secret(settings, "anthropic_api_key", "Anthropic"),
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    if selected == "google":
        ChatGoogleGenerativeAI = _optional_import(
            "langchain_google_genai", "ChatGoogleGenerativeAI", "google"
        )
        return ChatGoogleGenerativeAI(
            model=selected_model,
            google_api_key=_required_secret(settings, "google_api_key", "Google"),
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_tokens,
        )

    if selected == "groq":
        ChatGroq = _optional_import("langchain_groq", "ChatGroq", "groq")
        return ChatGroq(
            model=selected_model,
            api_key=_required_secret(settings, "groq_api_key", "Groq"),
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    if selected == "mistral":
        ChatMistralAI = _optional_import("langchain_mistralai", "ChatMistralAI", "mistral")
        return ChatMistralAI(
            model=selected_model,
            api_key=_required_secret(settings, "mistral_api_key", "Mistral"),
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    if selected == "huggingface_local":
        return _create_huggingface_local_model(settings, selected_model)

    raise ConfigurationError(f"Unsupported LLM provider: {selected}")


def _create_huggingface_local_model(settings: Settings, model_name: str) -> Any:
    """Load a local Transformers model only when explicitly requested."""
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
    except ImportError as exc:
        raise OptionalDependencyError(
            "Local Hugging Face inference needs transformers, torch, and accelerate. "
            "Run: pip install '.[local-hf]'"
        ) from exc

    HuggingFacePipeline = _optional_import(
        "langchain_huggingface", "HuggingFacePipeline", "local-hf"
    )
    tokenizer = AutoTokenizer.from_pretrained(
        model_name, trust_remote_code=settings.hf_trust_remote_code
    )
    model = AutoModelForCausalLM.from_pretrained(
        model_name, trust_remote_code=settings.hf_trust_remote_code
    )
    generation_kwargs: dict[str, Any] = {
        "max_new_tokens": settings.llm_max_tokens,
        "do_sample": settings.llm_temperature > 0,
    }
    if settings.llm_temperature > 0:
        generation_kwargs["temperature"] = settings.llm_temperature
    generator = pipeline(
        "text-generation",
        model=model,
        tokenizer=tokenizer,
        device=settings.hf_device,
        **generation_kwargs,
    )
    llm = HuggingFacePipeline(pipeline=generator)

    # ChatHuggingFace formats message prompts correctly when the installed version
    # provides it; falling back to the text runnable keeps old environments usable.
    try:
        ChatHuggingFace = _optional_import("langchain_huggingface", "ChatHuggingFace", "local-hf")
        return ChatHuggingFace(llm=llm)
    except OptionalDependencyError:
        return llm


def create_embeddings(settings: Settings) -> Any:
    """Build embeddings independently from the answer model provider."""
    if settings.embedding_provider == "huggingface":
        HuggingFaceEmbeddings = _optional_import(
            "langchain_huggingface", "HuggingFaceEmbeddings", "local-hf"
        )
        device = settings.embedding_device
        if device == "auto":
            try:
                import torch

                device = "cuda" if torch.cuda.is_available() else "cpu"
            except ImportError:
                device = "cpu"
        return HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": device},
            encode_kwargs={
                "batch_size": settings.embedding_batch_size,
                "normalize_embeddings": True,
            },
        )

    if settings.embedding_provider == "ollama":
        OllamaEmbeddings = _optional_import("langchain_ollama", "OllamaEmbeddings", "ollama")
        return OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url)

    if settings.embedding_provider == "openai":
        OpenAIEmbeddings = _optional_import("langchain_openai", "OpenAIEmbeddings", "openai")
        return OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=_required_secret(settings, "openai_api_key", "OpenAI embeddings"),
            base_url=settings.openai_base_url,
        )

    raise ConfigurationError(f"Unsupported embedding provider: {settings.embedding_provider}")


def provider_catalog(settings: Settings) -> list[dict[str, str | bool]]:
    """Return safe provider capability metadata for API consumers and the UI."""
    result: list[dict[str, str | bool]] = []
    for item in PROVIDERS:
        configured = True
        if item.required_setting:
            value = getattr(settings, item.required_setting)
            if hasattr(value, "get_secret_value"):
                value = value.get_secret_value()
            configured = bool(value)
        if item.name == "azure_openai":
            configured = configured and bool(settings.secret_value("azure_openai_api_key"))
        result.append(
            {
                "name": item.name,
                "category": item.category,
                "required_extra": item.required_extra,
                "configured": configured,
                "detail": item.detail,
            }
        )
    return result
