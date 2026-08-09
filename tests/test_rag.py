from pathlib import Path

from langchain_core.documents import Document

from cognitive_rag.config import Settings
from cognitive_rag.index import SearchHit
from cognitive_rag.rag import RAGService


def test_source_context_includes_stable_labels_and_provenance(tmp_path: Path) -> None:
    service = RAGService(Settings(data_dir=tmp_path / "data"))
    sources = service._sources_from_hits(
        [
            SearchHit(
                Document(
                    page_content="Annual leave is 25 days.",
                    metadata={
                        "document_id": "doc-1",
                        "filename": "handbook.pdf",
                        "page": 12,
                        "chunk_index": 3,
                    },
                ),
                0.87,
            )
        ]
    )

    assert sources[0]["label"] == "S1"
    assert sources[0]["page"] == 12
    assert "[S1] Source: handbook.pdf, page 12" in service._format_context(sources)
    assert "content" not in service._public_source(sources[0])
