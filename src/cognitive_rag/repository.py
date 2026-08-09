"""SQLite metadata repository.

Chroma owns vectors; this small relational store owns tenant boundaries, document
provenance, upload paths, and vector ids.  Keeping those concerns separate makes
collection deletion, document-level deletion, deduplication, and auditability
predictable.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from cognitive_rag.exceptions import ConflictError, NotFoundError
from cognitive_rag.utils import validate_identifier


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _serialize_datetime(value: datetime) -> str:
    return value.isoformat()


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass(frozen=True, slots=True)
class CollectionRecord:
    id: str
    owner_id: str
    name: str
    description: str | None
    vector_collection: str
    embedding_fingerprint: str
    created_at: datetime
    updated_at: datetime
    document_count: int = 0


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    id: str
    collection_id: str
    filename: str
    storage_path: str | None
    mime_type: str | None
    source_type: str
    source_url: str | None
    source_key: str | None
    content_hash: str
    chunk_count: int
    status: str
    error_message: str | None
    created_at: datetime


class SQLiteRepository:
    """Thread-safe, dependency-free metadata persistence for a local deployment."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            connection = self._connect()
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def _initialize(self) -> None:
        with self._transaction() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode = WAL;

                CREATE TABLE IF NOT EXISTS collections (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    vector_collection TEXT NOT NULL UNIQUE,
                    embedding_fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(owner_id, name)
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                    filename TEXT NOT NULL,
                    storage_path TEXT,
                    mime_type TEXT,
                    source_type TEXT NOT NULL,
                    source_url TEXT,
                    source_key TEXT,
                    content_hash TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'processing',
                    error_message TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_documents_collection
                    ON documents(collection_id);
                CREATE INDEX IF NOT EXISTS idx_documents_hash
                    ON documents(collection_id, content_hash);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_source_key
                    ON documents(collection_id, source_key)
                    WHERE source_key IS NOT NULL;

                CREATE TABLE IF NOT EXISTS document_chunks (
                    vector_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_document ON document_chunks(document_id);
                """
            )

    @staticmethod
    def _collection_from_row(
        row: sqlite3.Row, document_count: int | None = None
    ) -> CollectionRecord:
        row_values = dict(row)
        count = row_values.get("document_count", 0)
        return CollectionRecord(
            id=row["id"],
            owner_id=row["owner_id"],
            name=row["name"],
            description=row["description"],
            vector_collection=row["vector_collection"],
            embedding_fingerprint=row["embedding_fingerprint"],
            created_at=_parse_datetime(row["created_at"]),
            updated_at=_parse_datetime(row["updated_at"]),
            document_count=document_count if document_count is not None else count,
        )

    @staticmethod
    def _document_from_row(row: sqlite3.Row) -> DocumentRecord:
        return DocumentRecord(
            id=row["id"],
            collection_id=row["collection_id"],
            filename=row["filename"],
            storage_path=row["storage_path"],
            mime_type=row["mime_type"],
            source_type=row["source_type"],
            source_url=row["source_url"],
            source_key=row["source_key"],
            content_hash=row["content_hash"],
            chunk_count=row["chunk_count"],
            status=row["status"],
            error_message=row["error_message"],
            created_at=_parse_datetime(row["created_at"]),
        )

    def create_collection(
        self,
        *,
        owner_id: str,
        name: str,
        description: str | None,
        embedding_fingerprint: str,
    ) -> CollectionRecord:
        owner_id = validate_identifier(owner_id, "user_id")
        name = name.strip()
        if not name:
            raise ValueError("collection name cannot be empty")

        collection_id = uuid.uuid4().hex
        now = _now()
        record = CollectionRecord(
            id=collection_id,
            owner_id=owner_id,
            name=name,
            description=description.strip() if description else None,
            vector_collection=f"crag_{collection_id}",
            embedding_fingerprint=embedding_fingerprint,
            created_at=now,
            updated_at=now,
        )
        try:
            with self._transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO collections (
                        id, owner_id, name, description, vector_collection,
                        embedding_fingerprint, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.id,
                        record.owner_id,
                        record.name,
                        record.description,
                        record.vector_collection,
                        record.embedding_fingerprint,
                        _serialize_datetime(record.created_at),
                        _serialize_datetime(record.updated_at),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"A collection named '{name}' already exists for this user."
            ) from exc
        return record

    def list_collections(self, owner_id: str) -> list[CollectionRecord]:
        owner_id = validate_identifier(owner_id, "user_id")
        with self._transaction() as connection:
            rows = connection.execute(
                """
                SELECT c.*, COUNT(d.id) AS document_count
                FROM collections c
                LEFT JOIN documents d ON d.collection_id = c.id AND d.status = 'ready'
                WHERE c.owner_id = ?
                GROUP BY c.id
                ORDER BY c.updated_at DESC, c.name COLLATE NOCASE
                """,
                (owner_id,),
            ).fetchall()
        return [self._collection_from_row(row) for row in rows]

    def get_collection(self, collection_id: str, owner_id: str) -> CollectionRecord:
        owner_id = validate_identifier(owner_id, "user_id")
        with self._transaction() as connection:
            row = connection.execute(
                """
                SELECT c.*, COUNT(d.id) AS document_count
                FROM collections c
                LEFT JOIN documents d ON d.collection_id = c.id AND d.status = 'ready'
                WHERE c.id = ? AND c.owner_id = ?
                GROUP BY c.id
                """,
                (collection_id, owner_id),
            ).fetchone()
        if row is None:
            # Deliberately return one generic error for missing and foreign resources.
            raise NotFoundError("Collection not found.")
        return self._collection_from_row(row)

    def get_collection_by_name(self, name: str, owner_id: str) -> CollectionRecord:
        owner_id = validate_identifier(owner_id, "user_id")
        with self._transaction() as connection:
            row = connection.execute(
                """
                SELECT c.*, COUNT(d.id) AS document_count
                FROM collections c
                LEFT JOIN documents d ON d.collection_id = c.id AND d.status = 'ready'
                WHERE c.name = ? AND c.owner_id = ?
                GROUP BY c.id
                """,
                (name.strip(), owner_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("Collection not found.")
        return self._collection_from_row(row)

    def touch_collection(self, collection_id: str) -> None:
        with self._transaction() as connection:
            connection.execute(
                "UPDATE collections SET updated_at = ? WHERE id = ?",
                (_serialize_datetime(_now()), collection_id),
            )

    def create_document(
        self,
        *,
        collection_id: str,
        filename: str,
        content_hash: str,
        source_type: str,
        mime_type: str | None = None,
        storage_path: str | None = None,
        source_url: str | None = None,
        source_key: str | None = None,
    ) -> DocumentRecord:
        record = DocumentRecord(
            id=uuid.uuid4().hex,
            collection_id=collection_id,
            filename=filename,
            storage_path=storage_path,
            mime_type=mime_type,
            source_type=source_type,
            source_url=source_url,
            source_key=source_key,
            content_hash=content_hash,
            chunk_count=0,
            status="processing",
            error_message=None,
            created_at=_now(),
        )
        try:
            with self._transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO documents (
                        id, collection_id, filename, storage_path, mime_type, source_type,
                        source_url, source_key, content_hash, chunk_count, status,
                        error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.id,
                        record.collection_id,
                        record.filename,
                        record.storage_path,
                        record.mime_type,
                        record.source_type,
                        record.source_url,
                        record.source_key,
                        record.content_hash,
                        record.chunk_count,
                        record.status,
                        record.error_message,
                        _serialize_datetime(record.created_at),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                "This external source has already been indexed in the collection."
            ) from exc
        return record

    def find_ready_document_by_hash(
        self, collection_id: str, content_hash: str
    ) -> DocumentRecord | None:
        with self._transaction() as connection:
            row = connection.execute(
                """
                SELECT * FROM documents
                WHERE collection_id = ? AND content_hash = ? AND status = 'ready'
                ORDER BY created_at DESC LIMIT 1
                """,
                (collection_id, content_hash),
            ).fetchone()
        return self._document_from_row(row) if row else None

    def find_document_by_source_key(
        self, collection_id: str, source_key: str
    ) -> DocumentRecord | None:
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE collection_id = ? AND source_key = ?",
                (collection_id, source_key),
            ).fetchone()
        return self._document_from_row(row) if row else None

    def mark_document_ready(
        self, document_id: str, chunk_count: int, vector_ids: list[str]
    ) -> DocumentRecord:
        with self._transaction() as connection:
            connection.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
            connection.executemany(
                """
                INSERT INTO document_chunks (vector_id, document_id, chunk_index)
                VALUES (?, ?, ?)
                """,
                [(vector_id, document_id, index) for index, vector_id in enumerate(vector_ids)],
            )
            connection.execute(
                """
                UPDATE documents
                SET chunk_count = ?, status = 'ready', error_message = NULL
                WHERE id = ?
                """,
                (chunk_count, document_id),
            )
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError("Document not found.")
        return self._document_from_row(row)

    def mark_document_failed(self, document_id: str, message: str) -> None:
        with self._transaction() as connection:
            connection.execute(
                "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                (message[:1_000], document_id),
            )

    def list_documents(self, collection_id: str, owner_id: str) -> list[DocumentRecord]:
        self.get_collection(collection_id, owner_id)
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM documents WHERE collection_id = ? ORDER BY created_at DESC",
                (collection_id,),
            ).fetchall()
        return [self._document_from_row(row) for row in rows]

    def get_document(self, document_id: str, owner_id: str) -> DocumentRecord:
        owner_id = validate_identifier(owner_id, "user_id")
        with self._transaction() as connection:
            row = connection.execute(
                """
                SELECT d.* FROM documents d
                JOIN collections c ON c.id = d.collection_id
                WHERE d.id = ? AND c.owner_id = ?
                """,
                (document_id, owner_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("Document not found.")
        return self._document_from_row(row)

    def document_vector_ids(self, document_id: str) -> list[str]:
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT vector_id FROM document_chunks WHERE document_id = ? ORDER BY chunk_index",
                (document_id,),
            ).fetchall()
        return [row["vector_id"] for row in rows]

    def delete_document(self, document_id: str, owner_id: str) -> DocumentRecord:
        record = self.get_document(document_id, owner_id)
        with self._transaction() as connection:
            connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return record

    def delete_collection(
        self, collection_id: str, owner_id: str
    ) -> tuple[CollectionRecord, list[DocumentRecord]]:
        collection = self.get_collection(collection_id, owner_id)
        documents = self.list_documents(collection_id, owner_id)
        with self._transaction() as connection:
            connection.execute("DELETE FROM collections WHERE id = ?", (collection_id,))
        return collection, documents
