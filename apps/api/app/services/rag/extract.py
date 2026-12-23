"""Turn an uploaded file into text, keeping page numbers where the format has them."""

import io
from dataclasses import dataclass
from pathlib import PurePath

from docx import Document as DocxDocument
from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".mdx", ".rst"}


class ExtractionError(Exception):
    """The file could not be read; the message is safe to show to the user."""


@dataclass(frozen=True)
class Page:
    number: int | None  # 1-based page for PDFs, None for formats without pages
    text: str


def file_extension(filename: str) -> str:
    return PurePath(filename).suffix.lower()


def extract_pages(filename: str, data: bytes) -> list[Page]:
    ext = file_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise ExtractionError(
            f"Unsupported file type '{ext or filename}'. "
            f"Use one of: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    try:
        if ext == ".pdf":
            pages = _pdf(data)
        elif ext == ".docx":
            pages = _docx(data)
        else:
            pages = [Page(None, data.decode("utf-8", errors="replace"))]
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(
            f"Could not read this {ext} file; it may be corrupted or protected."
        ) from exc

    pages = [Page(p.number, p.text.strip()) for p in pages if p.text.strip()]
    if not pages:
        raise ExtractionError(
            "No text found in this file. Scanned PDFs (images) are not supported yet."
        )
    return pages


def _pdf(data: bytes) -> list[Page]:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ExtractionError("This PDF is password-protected.")
    return [
        Page(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)
    ]


def _docx(data: bytes) -> list[Page]:
    document = DocxDocument(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return [Page(None, "\n".join(parts))]
