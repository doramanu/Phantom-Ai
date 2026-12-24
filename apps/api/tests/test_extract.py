import io
import zipfile

import pytest
from docx import Document
from pypdf import PdfWriter

from app.services.rag import extract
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


def word_file(name: str, size: int) -> bytes:
    data = io.BytesIO()
    Document().save(data)
    with zipfile.ZipFile(data, "a", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr(name, b"0" * size)
    return data.getvalue()


@pytest.mark.parametrize(
    ("name", "mb"),
    [
        ("word/more.xml", extract.MAX_DOCX_XML_MB + 1),
        ("word/media/image1.png", extract.MAX_DOCX_MB + 1),
    ],
)
def test_a_word_file_that_unpacks_to_a_giant_is_refused(name, mb):
    data = word_file(name, mb * 1024 * 1024)
    assert len(data) < 1024 * 1024
    with pytest.raises(ExtractionError, match="unpacked"):
        extract_pages("small.docx", data)


@pytest.mark.parametrize("code", ["utf-16", "utf-8", "utf-8-sig"])
def test_text_files_from_windows_programs_can_be_read(code):
    [page] = extract_pages("notes.txt", "Größe: 5".encode(code))
    assert page.text == "Größe: 5"


def test_characters_the_database_refuses_are_left_out():
    [page] = extract_pages("notes.txt", b"one\x00 two")
    assert page.text == "one two"
