from pathlib import Path

import pytest

from cognitive_rag.exceptions import ConflictError, NotFoundError
from cognitive_rag.repository import SQLiteRepository


def test_collections_are_tenant_scoped_and_documents_track_vectors(tmp_path: Path) -> None:
    repository = SQLiteRepository(tmp_path / "metadata.sqlite3")
    collection = repository.create_collection(
        owner_id="alice",
        name="handbook",
        description="Policies",
        embedding_fingerprint="huggingface:multilingual",
    )

    assert repository.list_collections("alice")[0].id == collection.id
    with pytest.raises(NotFoundError):
        repository.get_collection(collection.id, "bob")
    with pytest.raises(ConflictError):
        repository.create_collection(
            owner_id="alice",
            name="handbook",
            description=None,
            embedding_fingerprint="huggingface:multilingual",
        )

    document = repository.create_document(
        collection_id=collection.id,
        filename="policy.md",
        content_hash="a" * 64,
        source_type="upload",
    )
    ready = repository.mark_document_ready(document.id, 2, [f"{document.id}:0", f"{document.id}:1"])

    assert ready.status == "ready"
    assert ready.chunk_count == 2
    assert repository.document_vector_ids(document.id) == [f"{document.id}:0", f"{document.id}:1"]
    assert repository.list_collections("alice")[0].document_count == 1

    deleted = repository.delete_document(document.id, "alice")
    assert deleted.id == document.id
    assert repository.document_vector_ids(document.id) == []
