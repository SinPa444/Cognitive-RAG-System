"""Chroma-backed indexing and retrieval with stable document-level vector ids."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import ConfigurationError, IngestionError, OptionalDependencyError
from cognitive_rag.providers import create_embeddings
from cognitive_rag.repository import CollectionRecord, DocumentRecord


@dataclass(frozen=True, slots=True)
class SearchHit:
    document: Document
    score: float | None


class ChromaIndex:
    """A per-collection Chroma adapter.

    Vectors are isolated in an opaque Chroma collection name. The SQLite repository
    maps that name to the authenticated owner and tracks every vector id, so deleting
    one uploaded document never requires rebuilding the entire collection.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.vector_dir.mkdir(parents=True, exist_ok=True)
        self._embeddings: Any | None = None

    @property
    def embeddings(self) -> Any:
        if self._embeddings is None:
            self._embeddings = create_embeddings(self.settings)
        return self._embeddings

    def _chroma(self, collection: CollectionRecord, *, needs_embeddings: bool = True) -> Any:
        try:
            from langchain_chroma import Chroma
        except ImportError as exc:
            raise OptionalDependencyError(
                "The local vector store is not installed. Run: pip install '.[vector]'"
            ) from exc
        return Chroma(
            collection_name=collection.vector_collection,
            persist_directory=str(self.settings.vector_dir),
            # Deleting known ids does not embed text. Keeping this None allows a
            # user to clean up an old collection even after changing model config.
            embedding_function=self.embeddings if needs_embeddings else None,
            collection_metadata={"hnsw:space": "cosine"},
        )

    def _assert_embedding_compatible(self, collection: CollectionRecord) -> None:
        if collection.embedding_fingerprint != self.settings.embedding_fingerprint:
            raise ConfigurationError(
                "This collection was indexed with "
                f"'{collection.embedding_fingerprint}', but the server currently uses "
                f"'{self.settings.embedding_fingerprint}'. Use the original embedding settings "
                "or create/re-index a new collection."
            )

    def split_documents(
        self, documents: Iterable[Document], record: DocumentRecord
    ) -> tuple[list[Document], list[str]]:
        """Chunk source documents while preserving full provenance in each chunk."""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
            separators=["\n\n", "\n", "۔", "؟", "!", "?", ". ", " ", ""],
        )
        enriched: list[Document] = []
        for document in documents:
            metadata = {
                **document.metadata,
                "document_id": record.id,
                "collection_id": record.collection_id,
                "filename": record.filename,
                "source_type": record.source_type,
            }
            if record.source_url:
                metadata["source_url"] = record.source_url
            enriched.append(Document(page_content=document.page_content, metadata=metadata))

        chunks = splitter.split_documents(enriched)
        if not chunks:
            raise IngestionError(f"No indexable chunks were produced for '{record.filename}'.")
        vector_ids: list[str] = []
        for index, chunk in enumerate(chunks):
            chunk.metadata["chunk_index"] = index
            vector_ids.append(f"{record.id}:{index}")
        return chunks, vector_ids

    def add_documents(
        self,
        collection: CollectionRecord,
        documents: Iterable[Document],
        record: DocumentRecord,
    ) -> list[str]:
        self._assert_embedding_compatible(collection)
        chunks, vector_ids = self.split_documents(documents, record)
        try:
            self._chroma(collection).add_documents(chunks, ids=vector_ids)
        except Exception as exc:
            raise IngestionError(f"Vector indexing failed for '{record.filename}': {exc}") from exc
        return vector_ids

    def search(self, collection: CollectionRecord, question: str) -> list[SearchHit]:
        self._assert_embedding_compatible(collection)
        store = self._chroma(collection)
        kwargs: dict[str, Any] = {"k": self.settings.retrieval_k}
        if self.settings.retrieval_score_threshold is not None:
            kwargs["score_threshold"] = self.settings.retrieval_score_threshold
        try:
            pairs = store.similarity_search_with_relevance_scores(question, **kwargs)
            return [SearchHit(document=document, score=float(score)) for document, score in pairs]
        except TypeError:
            # Older Chroma adapters don't accept score_threshold on this method.
            kwargs.pop("score_threshold", None)
            pairs = store.similarity_search_with_relevance_scores(question, **kwargs)
            return [SearchHit(document=document, score=float(score)) for document, score in pairs]
        except AttributeError:
            pairs = store.similarity_search_with_score(question, k=self.settings.retrieval_k)
            # Distance-to-score fallback. It is explicitly approximate but keeps the
            # public API stable across Chroma/LangChain versions.
            return [
                SearchHit(document=document, score=1.0 / (1.0 + float(distance)))
                for document, distance in pairs
            ]

    def delete_vector_ids(self, collection: CollectionRecord, vector_ids: list[str]) -> None:
        if not vector_ids:
            return
        try:
            self._chroma(collection, needs_embeddings=False).delete(ids=vector_ids)
        except Exception as exc:
            raise IngestionError(f"Could not remove document vectors: {exc}") from exc

    def delete_collection(self, collection: CollectionRecord) -> None:
        try:
            self._chroma(collection, needs_embeddings=False).delete_collection()
        except Exception as exc:
            raise IngestionError(f"Could not remove collection vectors: {exc}") from exc
