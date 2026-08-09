"""Typed, environment-driven application configuration.

No secrets or machine-specific paths belong in source control.  Every setting can be
configured through a ``COGNITIVE_RAG_*`` environment variable or a local ``.env``
file (see ``.env.example``).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LLMProvider = Literal[
    "ollama",
    "openai",
    "openai_compatible",
    "azure_openai",
    "anthropic",
    "google",
    "groq",
    "mistral",
    "huggingface_local",
]
EmbeddingProvider = Literal["huggingface", "ollama", "openai"]

DEFAULT_DOCUMENT_EXTENSIONS = (
    ".txt",
    ".md",
    ".markdown",
    ".rst",
    ".log",
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".xlsx",
    ".xls",
    ".xlsm",
    ".xlsb",
    ".ods",
    ".csv",
    ".tsv",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".htm",
    ".rtf",
    ".epub",
    ".odt",
    ".eml",
    ".zip",
    # Optional OCR/unstructured fallback formats.
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
    # Source files are useful technical documentation too.
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".sql",
    ".sh",
    ".toml",
    ".ini",
    ".cfg",
    ".properties",
)


class Settings(BaseSettings):
    """Runtime configuration for the API, workers, and CLI.

    Provider integrations are intentionally configured independently. This makes it
    possible to run completely locally with Ollama, switch to a hosted provider, or
    point at any OpenAI-compatible local server such as LM Studio, vLLM, llama.cpp,
    or LocalAI without touching application code.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="COGNITIVE_RAG_",
        extra="ignore",
    )

    app_name: str = "Cognitive RAG"
    environment: Literal["development", "test", "production"] = "development"
    data_dir: Path = Path("./data")
    log_level: str = "INFO"

    # HTTP/API security. API authentication is deliberately opt-in for local use.
    api_key: SecretStr | None = None
    require_user_id: bool = False
    cors_origins: Annotated[tuple[str, ...], NoDecode] = (
        "http://localhost:3000",
        "http://localhost:8000",
    )

    # Chat model selection.
    llm_provider: LLMProvider = "ollama"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=900, ge=64, le=16_384)
    allow_model_override: bool = False

    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    anthropic_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    mistral_api_key: SecretStr | None = None
    azure_openai_api_key: SecretStr | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_api_version: str = "2024-10-21"

    # Used only for the ``huggingface_local`` provider.
    hf_device: int = -1
    hf_trust_remote_code: bool = False

    # Embeddings and retrieval. Use a multilingual default for Persian + English.
    embedding_provider: EmbeddingProvider = "huggingface"
    embedding_model: str = "intfloat/multilingual-e5-base"
    embedding_device: str = "auto"
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    retrieval_k: int = Field(default=5, ge=1, le=20)
    retrieval_score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)

    # Chunking and built-in LangChain message history.
    chunk_size: int = Field(default=1_000, ge=200, le=8_000)
    chunk_overlap: int = Field(default=150, ge=0, le=2_000)
    memory_window_messages: int = Field(default=12, ge=0, le=100)

    # Ingestion safety limits.
    max_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1_024)
    max_archive_files: int = Field(default=200, ge=1, le=5_000)
    max_archive_uncompressed_bytes: int = Field(default=250 * 1024 * 1024, ge=1_024)
    allowed_extensions: Annotated[tuple[str, ...], NoDecode] = DEFAULT_DOCUMENT_EXTENSIONS

    # RSS/networking controls.
    rss_request_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    rss_max_entries: int = Field(default=25, ge=1, le=200)
    rss_allow_private_hosts: bool = False
    rss_user_agent: str = "CognitiveRAG/1.0 (+https://github.com/SinPa444/Cognitive-RAG-System)"

    @field_validator("cors_origins", "allowed_extensions", mode="before")
    @classmethod
    def parse_csv_or_sequence(cls, value: object) -> object:
        """Accept a comma-separated env value as well as a native sequence."""
        if isinstance(value, str):
            return tuple(item.strip() for item in value.split(",") if item.strip())
        return value

    @field_validator("allowed_extensions")
    @classmethod
    def normalize_extensions(cls, extensions: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(
            sorted(
                {
                    extension.lower() if extension.startswith(".") else f".{extension.lower()}"
                    for extension in extensions
                }
            )
        )
        if not normalized:
            raise ValueError("At least one upload extension must be allowed.")
        return normalized

    @model_validator(mode="after")
    def validate_chunking(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def vector_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def metadata_db_path(self) -> Path:
        return self.data_dir / "metadata.sqlite3"

    @property
    def history_db_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'history.sqlite3'}"

    @property
    def embedding_fingerprint(self) -> str:
        """Identity stored with each collection to prevent mixed embedding spaces."""
        return f"{self.embedding_provider}:{self.embedding_model}"

    def secret_value(self, field_name: str) -> str | None:
        value = getattr(self, field_name)
        return value.get_secret_value() if isinstance(value, SecretStr) else value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings object for the process lifetime."""
    return Settings()
