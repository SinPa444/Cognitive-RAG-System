"""Pydantic contracts shared by the FastAPI layer and the Python service API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from cognitive_rag.config import LLMProvider
from cognitive_rag.utils import validate_identifier


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CollectionCreateRequest(APIModel):
    name: str = Field(min_length=1, max_length=120, examples=["product-handbook"])
    description: str | None = Field(default=None, max_length=1_000)


class CollectionResponse(APIModel):
    id: str
    name: str
    description: str | None = None
    owner_id: str
    embedding_fingerprint: str
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentResponse(APIModel):
    id: str
    collection_id: str
    filename: str
    mime_type: str | None = None
    source_type: str
    source_url: str | None = None
    content_hash: str
    chunk_count: int
    status: str
    created_at: datetime
    error_message: str | None = None


class IngestionResponse(APIModel):
    document: DocumentResponse
    duplicate: bool = False
    message: str


class UploadFailure(APIModel):
    filename: str
    detail: str


class BatchIngestionResponse(APIModel):
    results: list[IngestionResponse]
    failures: list[UploadFailure] = Field(default_factory=list)


class SourceResponse(APIModel):
    label: str
    document_id: str
    filename: str
    chunk_index: int
    score: float | None = None
    page: int | None = None
    source_url: str | None = None
    preview: str


class ModelOverride(APIModel):
    provider: LLMProvider | None = None
    model: str | None = Field(default=None, min_length=1, max_length=300)


class ChatRequest(APIModel):
    collection_id: str = Field(min_length=8, max_length=64)
    question: str = Field(min_length=1, max_length=20_000)
    conversation_id: str = Field(default="default", min_length=1, max_length=128)
    model_override: ModelOverride | None = None

    @field_validator("conversation_id")
    @classmethod
    def validate_conversation_id(cls, value: str) -> str:
        return validate_identifier(value, "conversation_id")


class ChatResponse(APIModel):
    answer: str
    conversation_id: str
    collection_id: str
    provider: str
    model: str
    sources: list[SourceResponse]


class HistoryMessageResponse(APIModel):
    role: str
    content: str
    created_at: datetime | None = None


class RSSIngestRequest(APIModel):
    feed_url: str = Field(min_length=8, max_length=2_048)
    max_entries: int | None = Field(default=None, ge=1, le=200)


class RSSIngestResponse(APIModel):
    feed_url: str
    discovered: int
    indexed: int
    duplicates: int
    failures: list[str] = Field(default_factory=list)


class ProviderInfo(APIModel):
    name: str
    category: str
    required_extra: str
    configured: bool
    detail: str


class HealthResponse(APIModel):
    status: str
    version: str
    environment: str


class ErrorResponse(APIModel):
    detail: str
    code: str
    context: dict[str, Any] | None = None
