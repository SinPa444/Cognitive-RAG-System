from pathlib import Path

from fastapi.testclient import TestClient

from cognitive_rag.api import create_app
from cognitive_rag.config import Settings


def test_health_is_public_and_provider_catalog_can_be_protected(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", api_key="test-secret")
    app = create_app(settings, service_factory=lambda _: object())

    with TestClient(app) as client:
        root = client.get("/", follow_redirects=False)
        assert root.status_code == 307
        assert root.headers["location"] == "/docs"

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        unauthorized = client.get("/v1/providers")
        assert unauthorized.status_code == 401

        providers = client.get("/v1/providers", headers={"X-API-Key": "test-secret"})
        assert providers.status_code == 200
        assert any(item["name"] == "ollama" for item in providers.json())
