from pathlib import Path

import pytest
from pydantic import ValidationError

from cognitive_rag.config import Settings


def test_settings_normalize_environment_sequences(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "state",
        cors_origins="https://app.example, https://admin.example",
        allowed_extensions="txt,PDF,.Md",
    )

    assert settings.cors_origins == ("https://app.example", "https://admin.example")
    assert settings.allowed_extensions == (".md", ".pdf", ".txt")
    assert settings.history_db_url.endswith("state/history.sqlite3")
    assert settings.embedding_fingerprint == "huggingface:intfloat/multilingual-e5-base"


def test_settings_parse_comma_separated_environment_sequences(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COGNITIVE_RAG_CORS_ORIGINS", "https://app.example,https://admin.example")
    monkeypatch.setenv("COGNITIVE_RAG_ALLOWED_EXTENSIONS", "txt,PDF,.Md")

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ("https://app.example", "https://admin.example")
    assert settings.allowed_extensions == (".md", ".pdf", ".txt")


def test_settings_reject_invalid_chunk_configuration() -> None:
    with pytest.raises(ValidationError, match="chunk_overlap"):
        Settings(chunk_size=500, chunk_overlap=500)
