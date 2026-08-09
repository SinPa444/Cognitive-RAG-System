import zipfile
from pathlib import Path

import pytest

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import IngestionError
from cognitive_rag.loaders import DocumentLoader


def test_loader_preserves_provenance_for_text_json_and_csv(tmp_path: Path) -> None:
    loader = DocumentLoader(Settings(data_dir=tmp_path / "data"))

    text_path = tmp_path / "guide.md"
    text_path.write_text("# راهنما\n\nسلام دنیا", encoding="utf-8")
    text_docs = loader.load(text_path)
    assert text_docs[0].metadata["filename"] == "guide.md"
    assert "سلام" in text_docs[0].page_content

    json_path = tmp_path / "items.json"
    json_path.write_text('[{"name": "آلفا"}, {"name": "beta"}]', encoding="utf-8")
    json_docs = loader.load(json_path)
    assert len(json_docs) == 2
    assert json_docs[1].metadata["record"] == 2

    csv_path = tmp_path / "table.csv"
    csv_path.write_text("name,team\nSina,AI\n", encoding="utf-8")
    csv_docs = loader.load(csv_path)
    assert csv_docs[0].metadata["row"] == 2
    assert "team: AI" in csv_docs[0].page_content


def test_loader_handles_safe_zip_members_with_archive_provenance(tmp_path: Path) -> None:
    archive_path = tmp_path / "knowledge.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("guides/leave.md", "Annual leave is 25 days.")

    loaded = DocumentLoader(Settings(data_dir=tmp_path / "data")).load(archive_path)

    assert loaded[0].metadata["source"] == str(archive_path)
    assert loaded[0].metadata["filename"] == "knowledge.zip"
    assert loaded[0].metadata["archive_member"] == "guides/leave.md"


def test_loader_rejects_path_traversal_inside_zip(tmp_path: Path) -> None:
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../escape.txt", "not allowed")

    loader = DocumentLoader(Settings(data_dir=tmp_path / "data"))
    with pytest.raises(IngestionError, match="unsafe path"):
        loader.load(archive_path)
