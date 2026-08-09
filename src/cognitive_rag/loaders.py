"""Safe, provenance-preserving loaders for common office, web, and data formats.

The registry favours lightweight native parsers for predictable formats and offers
an optional ``unstructured`` fallback for legacy/less-common office documents and
OCR-capable formats. Every returned LangChain ``Document`` retains its source,
filename, and format-specific metadata (page, slide, sheet, row, ...).
"""

from __future__ import annotations

import csv
import email
import json
import re
import shutil
import tempfile
import zipfile
from email import policy
from email.message import Message
from pathlib import Path

from defusedxml import ElementTree
from langchain_core.documents import Document

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import (
    IngestionError,
    OptionalDependencyError,
    UnsupportedDocumentType,
)

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".rst",
    ".log",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".sql",
    ".sh",
    ".toml",
    ".ini",
    ".cfg",
    ".properties",
}

UNSTRUCTURED_FALLBACK_EXTENSIONS = {
    ".doc",
    ".ppt",
    ".odt",
    ".epub",
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
}


class DocumentLoader:
    """Dispatch a file to the appropriate parser without losing document lineage."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def load(self, path: Path, *, _archive_depth: int = 0) -> list[Document]:
        path = Path(path)
        if not path.is_file():
            raise IngestionError(f"Uploaded file no longer exists: {path.name}")
        suffix = path.suffix.lower()
        if suffix not in self.settings.allowed_extensions:
            supported = ", ".join(sorted(self.settings.allowed_extensions))
            raise UnsupportedDocumentType(
                f"'{suffix or 'no extension'}' is not enabled. Allowed extensions: {supported}"
            )

        try:
            if suffix in TEXT_EXTENSIONS:
                documents = self._load_text(path)
            elif suffix == ".pdf":
                documents = self._load_pdf(path)
            elif suffix == ".docx":
                documents = self._load_docx(path)
            elif suffix == ".pptx":
                documents = self._load_pptx(path)
            elif suffix in {".csv", ".tsv"}:
                documents = self._load_delimited(path, delimiter="\t" if suffix == ".tsv" else ",")
            elif suffix in {".xlsx", ".xls", ".xlsm", ".xlsb", ".ods"}:
                documents = self._load_spreadsheet(path)
            elif suffix in {".json", ".jsonl"}:
                documents = self._load_json(path)
            elif suffix in {".yaml", ".yml"}:
                documents = self._load_yaml(path)
            elif suffix == ".xml":
                documents = self._load_xml(path)
            elif suffix in {".html", ".htm"}:
                documents = self._load_html(path)
            elif suffix == ".rtf":
                documents = self._load_rtf(path)
            elif suffix == ".eml":
                documents = self._load_email(path)
            elif suffix == ".zip":
                documents = self._load_zip(path, _archive_depth)
            elif suffix in UNSTRUCTURED_FALLBACK_EXTENSIONS:
                documents = self._load_with_unstructured(path)
            else:
                # Future extensions can be enabled in Settings and handled through
                # Unstructured without code changes.
                documents = self._load_with_unstructured(path)
        except (IngestionError, OptionalDependencyError, UnsupportedDocumentType):
            raise
        except Exception as exc:  # Normalize third-party parser failures for callers.
            raise IngestionError(f"Could not parse '{path.name}': {exc}") from exc

        normalized = self._normalize(documents, path)
        if not normalized:
            raise IngestionError(f"No readable text was found in '{path.name}'.")
        return normalized

    @staticmethod
    def _decode(path: Path) -> str:
        raw = path.read_bytes()
        try:
            from charset_normalizer import from_bytes

            match = from_bytes(raw).best()
            if match is not None:
                return str(match)
        except ImportError:
            pass
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1256", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def _normalize(self, documents: list[Document], path: Path) -> list[Document]:
        result: list[Document] = []
        for document in documents:
            text = re.sub(r"\n{3,}", "\n\n", str(document.page_content or "")).strip()
            if not text:
                continue
            # The outer file path is authoritative. In particular, archive members
            # are extracted to a temporary directory and must not leave a stale
            # temporary path as the public source provenance.
            metadata = {
                **(document.metadata or {}),
                "source": str(path),
                "filename": path.name,
                "file_extension": path.suffix.lower(),
            }
            # Chroma metadata must be non-null scalar values; retain nested values
            # as JSON rather than dropping source-specific provenance.
            metadata = {
                key: value
                if isinstance(value, (str, int, float, bool))
                else json.dumps(value, ensure_ascii=False)
                for key, value in metadata.items()
                if value is not None
            }
            result.append(Document(page_content=text, metadata=metadata))
        return result

    def _load_text(self, path: Path) -> list[Document]:
        return [Document(page_content=self._decode(path), metadata={})]

    def _load_pdf(self, path: Path) -> list[Document]:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise OptionalDependencyError(
                "PDF support requires pypdf. Run: pip install '.[documents]'"
            ) from exc
        reader = PdfReader(str(path))
        return [
            Document(page_content=page.extract_text() or "", metadata={"page": page_number})
            for page_number, page in enumerate(reader.pages, start=1)
        ]

    def _load_docx(self, path: Path) -> list[Document]:
        try:
            from docx import Document as WordDocument
        except ImportError as exc:
            raise OptionalDependencyError(
                "DOCX support requires python-docx. Run: pip install '.[documents]'"
            ) from exc
        document = WordDocument(str(path))
        paragraphs = [
            paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()
        ]
        tables: list[str] = []
        for table_index, table in enumerate(document.tables, start=1):
            for row in table.rows:
                values = [cell.text.strip() for cell in row.cells]
                if any(values):
                    tables.append(f"Table {table_index}: " + " | ".join(values))
        return [Document(page_content="\n".join([*paragraphs, *tables]), metadata={})]

    def _load_pptx(self, path: Path) -> list[Document]:
        try:
            from pptx import Presentation
        except ImportError as exc:
            raise OptionalDependencyError(
                "PPTX support requires python-pptx. Run: pip install '.[documents]'"
            ) from exc
        presentation = Presentation(str(path))
        documents: list[Document] = []
        for slide_number, slide in enumerate(presentation.slides, start=1):
            text: list[str] = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False) and shape.text.strip():
                    text.append(shape.text.strip())
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        values = [cell.text.strip() for cell in row.cells]
                        if any(values):
                            text.append(" | ".join(values))
            documents.append(
                Document(page_content="\n".join(text), metadata={"slide": slide_number})
            )
        return documents

    def _load_delimited(self, path: Path, delimiter: str) -> list[Document]:
        text = self._decode(path)
        reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
        documents: list[Document] = []
        for row_number, row in enumerate(reader, start=2):
            fields = [
                f"{key}: {value}"
                for key, value in row.items()
                if value is not None and str(value).strip()
            ]
            if fields:
                documents.append(
                    Document(page_content="\n".join(fields), metadata={"row": row_number})
                )
        return documents

    def _load_spreadsheet(self, path: Path) -> list[Document]:
        try:
            import pandas as pd
        except ImportError as exc:
            raise OptionalDependencyError(
                "Spreadsheet support requires pandas and an engine such as openpyxl. "
                "Run: pip install '.[documents]'"
            ) from exc

        try:
            sheets = pd.read_excel(path, sheet_name=None)
        except ImportError as exc:
            raise OptionalDependencyError(
                f"The required reader for '{path.suffix}' is not installed. "
                "Run: pip install '.[documents]'"
            ) from exc
        documents: list[Document] = []
        for sheet_name, frame in sheets.items():
            frame = frame.fillna("")
            for index, row in frame.iterrows():
                fields = [
                    f"{column}: {value}"
                    for column, value in row.to_dict().items()
                    if str(value).strip()
                ]
                if fields:
                    documents.append(
                        Document(
                            page_content="\n".join(fields),
                            metadata={"sheet": str(sheet_name), "row": int(index) + 2},
                        )
                    )
        return documents

    def _load_json(self, path: Path) -> list[Document]:
        text = self._decode(path)
        if path.suffix.lower() == ".jsonl":
            values = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            values = json.loads(text)
        records = values if isinstance(values, list) else [values]
        return [
            Document(
                page_content=json.dumps(record, ensure_ascii=False, indent=2, default=str),
                metadata={"record": index},
            )
            for index, record in enumerate(records, start=1)
        ]

    def _load_yaml(self, path: Path) -> list[Document]:
        try:
            import yaml
        except ImportError as exc:
            raise OptionalDependencyError(
                "YAML support requires PyYAML. Run: pip install '.[documents]'"
            ) from exc
        value = yaml.safe_load(self._decode(path))
        records = value if isinstance(value, list) else [value]
        return [
            Document(
                page_content=yaml.safe_dump(record, allow_unicode=True, sort_keys=False),
                metadata={"record": index},
            )
            for index, record in enumerate(records, start=1)
        ]

    def _load_xml(self, path: Path) -> list[Document]:
        root = ElementTree.fromstring(self._decode(path))
        records: list[Document] = []
        children = list(root) or [root]
        for index, node in enumerate(children, start=1):
            chunks: list[str] = []
            for element in node.iter():
                label = element.tag.rsplit("}", maxsplit=1)[-1]
                text = (element.text or "").strip()
                if text:
                    chunks.append(f"{label}: {text}")
                for key, value in element.attrib.items():
                    chunks.append(f"{label}.{key}: {value}")
            if chunks:
                records.append(
                    Document(
                        page_content="\n".join(chunks), metadata={"record": index, "root": root.tag}
                    )
                )
        return records

    def _load_html(self, path: Path) -> list[Document]:
        try:
            from bs4 import BeautifulSoup
        except ImportError as exc:
            raise OptionalDependencyError(
                "HTML support requires beautifulsoup4. Run: pip install '.[documents]'"
            ) from exc
        soup = BeautifulSoup(self._decode(path), "html.parser")
        for element in soup(["script", "style", "noscript", "svg"]):
            element.decompose()
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        text = soup.get_text("\n", strip=True)
        return [Document(page_content=text, metadata={"title": title} if title else {})]

    def _load_rtf(self, path: Path) -> list[Document]:
        # A conservative fallback for simple RTF. Complex RTF is better handled by
        # the optional Unstructured integration, but this gives users usable text
        # without a native binary dependency.
        raw = self._decode(path)
        text = re.sub(r"\\'[0-9a-fA-F]{2}", " ", raw)
        text = re.sub(r"\\[a-zA-Z]+-?\d* ?", " ", text)
        text = text.replace("{", " ").replace("}", " ")
        return [Document(page_content=re.sub(r"\s+", " ", text), metadata={})]

    def _load_email(self, path: Path) -> list[Document]:
        message: Message = email.message_from_bytes(path.read_bytes(), policy=policy.default)
        body_parts: list[str] = []
        for part in message.walk():
            if part.get_content_maintype() == "multipart" or part.get_filename():
                continue
            if part.get_content_type() == "text/plain":
                try:
                    body_parts.append(part.get_content())
                except Exception:
                    continue
        headers = [
            f"From: {message.get('From', '')}",
            f"To: {message.get('To', '')}",
            f"Subject: {message.get('Subject', '')}",
            f"Date: {message.get('Date', '')}",
        ]
        return [Document(page_content="\n".join([*headers, "", *body_parts]), metadata={})]

    def _load_zip(self, path: Path, depth: int) -> list[Document]:
        if depth >= 2:
            raise IngestionError("Nested archives deeper than two levels are not allowed.")
        documents: list[Document] = []
        with (
            zipfile.ZipFile(path) as archive,
            tempfile.TemporaryDirectory(prefix="cognitive-rag-") as temporary,
        ):
            members = [member for member in archive.infolist() if not member.is_dir()]
            if len(members) > self.settings.max_archive_files:
                raise IngestionError(
                    f"Archive contains more than {self.settings.max_archive_files} files."
                )
            total_size = sum(member.file_size for member in members)
            if total_size > self.settings.max_archive_uncompressed_bytes:
                raise IngestionError("Archive exceeds the configured uncompressed-size limit.")

            root = Path(temporary)
            for member in members:
                relative = Path(member.filename)
                if relative.is_absolute() or ".." in relative.parts:
                    raise IngestionError("Archive contains an unsafe path.")
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)
                try:
                    loaded = self.load(target, _archive_depth=depth + 1)
                except UnsupportedDocumentType:
                    # A mixed archive can contain non-document files. At least one
                    # supported member must still be found or an error is raised.
                    continue
                for document in loaded:
                    document.metadata.update(
                        {"archive": path.name, "archive_member": member.filename}
                    )
                documents.extend(loaded)
        return documents

    def _load_with_unstructured(self, path: Path) -> list[Document]:
        try:
            from unstructured.partition.auto import partition
        except ImportError as exc:
            raise UnsupportedDocumentType(
                f"'{path.suffix}' needs the optional universal loader. Install with: "
                "pip install '.[unstructured]'"
            ) from exc
        elements = partition(filename=str(path))
        return [
            Document(page_content=str(element), metadata={})
            for element in elements
            if str(element).strip()
        ]

    @staticmethod
    def capability_summary() -> dict[str, list[str]]:
        """Expose loader capabilities in an API/UI-friendly form."""
        return {
            "native": sorted(
                TEXT_EXTENSIONS
                | {
                    ".pdf",
                    ".docx",
                    ".pptx",
                    ".csv",
                    ".tsv",
                    ".xlsx",
                    ".xls",
                    ".xlsm",
                    ".xlsb",
                    ".ods",
                    ".json",
                    ".jsonl",
                    ".yaml",
                    ".yml",
                    ".xml",
                    ".html",
                    ".htm",
                    ".rtf",
                    ".eml",
                    ".zip",
                }
            ),
            "unstructured_fallback": sorted(UNSTRUCTURED_FALLBACK_EXTENSIONS),
        }
