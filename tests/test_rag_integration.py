from pathlib import Path

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

import cognitive_rag.rag as rag_module
from cognitive_rag.config import Settings
from cognitive_rag.rag import RAGService


class FakeEmbeddings:
    """Deterministic in-process embeddings used to exercise Chroma without a model server."""

    @staticmethod
    def _vector(text: str) -> list[float]:
        return [float(len(text) % 13), float(sum(map(ord, text)) % 17), 1.0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def test_ingest_retrieve_chat_and_native_persistent_memory(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(
        data_dir=tmp_path / "data", embedding_provider="ollama", embedding_model="test"
    )
    service = RAGService(settings)
    service.index._embeddings = FakeEmbeddings()
    collection = service.create_collection(user_id="alice", name="policies")

    source = tmp_path / "policy.md"
    source.write_text("Annual leave is 25 days. کارکنان ۲۵ روز مرخصی دارند.", encoding="utf-8")
    ingested = service.ingest_file(user_id="alice", collection_id=collection.id, path=source)
    assert ingested.document.status == "ready"

    monkeypatch.setattr(
        rag_module,
        "create_chat_model",
        lambda *_args, **_kwargs: RunnableLambda(lambda _prompt: AIMessage(content="25 days [S1]")),
    )
    answer = service.answer(
        user_id="alice",
        collection_id=collection.id,
        conversation_id="onboarding",
        question="How many leave days are available?",
    )

    assert answer.answer == "25 days [S1]"
    assert answer.sources[0]["filename"] == "policy.md"
    assert [
        message["role"]
        for message in service.list_history(
            user_id="alice", collection_id=collection.id, conversation_id="onboarding"
        )
    ] == ["human", "ai"]

    # Deletion uses known vector ids and remains possible even after an operator
    # changes embedding settings for future collections.
    settings.embedding_model = "different-future-model"
    service.delete_document(user_id="alice", document_id=ingested.document.id)
    assert service.list_documents(user_id="alice", collection_id=collection.id) == []
