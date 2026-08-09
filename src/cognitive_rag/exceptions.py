"""Domain-specific errors translated cleanly by the API and CLI."""

from __future__ import annotations


class CognitiveRAGError(Exception):
    """Base error for expected application failures."""


class ConfigurationError(CognitiveRAGError):
    """A provider or runtime setting is incomplete or invalid."""


class OptionalDependencyError(ConfigurationError):
    """An enabled capability needs an optional installation extra."""


class NotFoundError(CognitiveRAGError):
    """A requested resource does not exist or does not belong to the caller."""


class ConflictError(CognitiveRAGError):
    """The requested operation conflicts with current persisted state."""


class UnsupportedDocumentType(CognitiveRAGError):
    """The selected loader cannot safely process the uploaded file."""


class IngestionError(CognitiveRAGError):
    """The document could not be parsed, chunked, or indexed."""


class UnsafeRemoteURLError(CognitiveRAGError):
    """An RSS URL resolves to a private or otherwise unsafe destination."""
