from pathlib import Path

import pytest

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import UnsafeRemoteURLError
from cognitive_rag.rss import RSSIngestor


def test_canonicalize_url_removes_tracking_parameters() -> None:
    result = RSSIngestor.canonicalize_url(
        "HTTPS://Example.com/news/?utm_source=rss&id=42&fbclid=tracking#section"
    )
    assert result == "https://example.com/news?id=42"


def test_rss_blocks_private_network_targets_by_default(tmp_path: Path) -> None:
    ingestor = RSSIngestor(Settings(data_dir=tmp_path / "data"), service=object())

    with pytest.raises(UnsafeRemoteURLError, match="private"):
        ingestor._assert_safe_remote_url("http://127.0.0.1/internal-feed")
