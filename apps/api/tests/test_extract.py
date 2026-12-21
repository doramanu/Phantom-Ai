import io

import pytest
from docx import Document
from pypdf import PdfWriter

from app.services.rag.extract import ExtractionError, extract_pages


def test_plain_text_and_markdown():
    pages = extract_pages("notes.md", b"# Title\n\nSome text")

    assert len(pages) == 1 and pages[0].number is None
    assert "Some text" in pages[0].text


def test_docx_paragraphs_and_tables():
    doc = Document()
    doc.add_paragraph("Leave policy")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Annual"
    table.rows[0].cells[1].text = "20 days"
    buffer = io.BytesIO()
    doc.save(buffer)

    (page,) = extract_pages("policy.docx", buffer.getvalue())

    assert "Leave policy" in page.text
    assert "Annual | 20 days" in page.text


def test_pdf_without_text_is_rejected_with_helpful_message():
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)  # like a scanned/image-only page
    buffer = io.BytesIO()
    writer.write(buffer)

    with pytest.raises(ExtractionError, match="No text found"):
        extract_pages("scan.pdf", buffer.getvalue())


def test_corrupt_pdf_is_a_clean_error():
    with pytest.raises(ExtractionError, match="Could not read"):
        extract_pages("broken.pdf", b"not really a pdf")


@pytest.mark.parametrize("name", ["virus.exe", "archive.zip", "noextension"])
def test_unsupported_types_rejected(name):
    with pytest.raises(ExtractionError, match="Unsupported"):
        extract_pages(name, b"data")


def test_empty_text_file_rejected():
    with pytest.raises(ExtractionError, match="No text found"):
        extract_pages("empty.txt", b"   \n  ")
