"""Turn an uploaded file into text, keeping page numbers where the format has them."""

import codecs
import io
import zipfile
from dataclasses import dataclass
from pathlib import PurePath

from docx import Document as DocxDocument
from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".mdx", ".rst"}
# A Word file is a ZIP file: a tiny one can unpack to gigabytes.
MAX_DOCX_XML_MB = 15
MAX_DOCX_MB = 100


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
            pages = [Page(None, _decode(data))]
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(
            f"Could not read this {ext} file; it may be corrupted or protected."
        ) from exc

    # The database cannot store NUL characters.
    pages = [Page(p.number, p.text.replace("\x00", "").strip()) for p in pages]
    pages = [p for p in pages if p.text]
    if not pages:
        raise ExtractionError(
            "No text found in this file. Scanned PDFs (images) are not supported yet."
        )
    return pages


def _decode(data: bytes) -> str:
    """UTF-8, or UTF-16 if the file says so at its start (some Windows programs)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def _pdf(data: bytes) -> list[Page]:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ExtractionError("This PDF is password-protected.")
    return [
        Page(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)
    ]


def _docx(data: bytes) -> list[Page]:
    with zipfile.ZipFile(io.BytesIO(data)) as packed:
        sizes = [(f.filename.lower(), f.file_size) for f in packed.infolist()]
    xml = sum(size for name, size in sizes if name.endswith((".xml", ".rels")))
    total = sum(size for _, size in sizes)
    if xml > MAX_DOCX_XML_MB * 1024 * 1024 or total > MAX_DOCX_MB * 1024 * 1024:
        raise ExtractionError("This Word file is too large when it is unpacked.")
    document = DocxDocument(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return [Page(None, "\n".join(parts))]
