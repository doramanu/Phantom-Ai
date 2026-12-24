"""Split page text into overlapping, paragraph-aware chunks for embedding."""

import re
from dataclasses import dataclass

from app.services.rag.extract import Page

CHUNK_SIZE = 1000  # characters (~250 tokens): small enough to be precise
CHUNK_OVERLAP = 150  # characters carried into the next chunk to keep context


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str
    page: int | None


def _split_long(text: str, size: int) -> list[str]:
    """Break an over-long paragraph on sentence ends, then hard-cut as a last resort."""
    pieces: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(sentence) > size:  # e.g. a huge table row with no punctuation
            if current:
                pieces.append(current)
                current = ""
            cuts = [sentence[i : i + size] for i in range(0, len(sentence), size)]
            pieces += cuts[:-1]
            sentence = cuts[-1]
        if current and len(current) + 1 + len(sentence) > size:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_pages(
    pages: list[Page], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[Chunk]:
    chunks: list[Chunk] = []

    for page in pages:
        paragraphs: list[str] = []
        for para in re.split(r"\n\s*\n|\r\n\s*\r\n", page.text):
            para = " ".join(para.split())
            if not para:
                continue
            paragraphs.extend(_split_long(para, size) if len(para) > size else [para])

        current = ""
        for para in paragraphs:
            if current and len(current) + 2 + len(para) > size:
                chunks.append(Chunk(len(chunks), current, page.number))
                # start the next chunk with the tail of this one (overlap)
                tail = current[-overlap:] if overlap else ""
                tail = tail[tail.find(" ") + 1 :] if " " in tail else tail
                current = f"{tail}\n\n{para}".strip()
            else:
                current = f"{current}\n\n{para}".strip()
        if current:
            chunks.append(Chunk(len(chunks), current, page.number))

    return chunks
