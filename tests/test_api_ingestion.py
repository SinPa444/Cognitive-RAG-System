from pathlib import Path

from fastapi.testclient import TestClient

from cognitive_rag.api import create_app
from cognitive_rag.config import Settings
from cognitive_rag.rag import RAGService


class FakeEmbeddings:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


def test_upload_and_document_lifecycle_api(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data", embedding_provider="ollama", embedding_model="test"
    )

    def service_factory(_: Settings) -> RAGService:
        service = RAGService(settings)
        service.index._embeddings = FakeEmbeddings()
        return service

    with TestClient(create_app(settings, service_factory=service_factory)) as client:
        headers = {"X-User-ID": "alice"}
        collection = client.post("/v1/collections", json={"name": "handbook"}, headers=headers)
        assert collection.status_code == 201
        collection_id = collection.json()["id"]

        uploaded = client.post(
            f"/v1/collections/{collection_id}/documents",
            headers=headers,
            files=[("files", ("guide.md", b"Leave is 25 days.", "text/markdown"))],
        )
        assert uploaded.status_code == 201
        body = uploaded.json()
        assert body["failures"] == []
        assert body["results"][0]["document"]["status"] == "ready"
        document_id = body["results"][0]["document"]["id"]

        listed = client.get(f"/v1/collections/{collection_id}/documents", headers=headers)
        assert listed.status_code == 200
        assert listed.json()[0]["filename"] == "guide.md"

        deleted = client.delete(f"/v1/documents/{document_id}", headers=headers)
        assert deleted.status_code == 204
