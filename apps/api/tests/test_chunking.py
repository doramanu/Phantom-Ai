import time

from app.services.rag.chunking import chunk_pages
from app.services.rag.extract import Page


def test_short_text_is_one_chunk_with_page():
    chunks = chunk_pages([Page(3, "Hello world.")])

    assert len(chunks) == 1
    assert (chunks[0].index, chunks[0].content, chunks[0].page) == (
        0,
        "Hello world.",
        3,
    )


def test_paragraphs_are_packed_up_to_size_and_split_after():
    paras = [f"Paragraph {i}. " + "word " * 40 for i in range(10)]  # ~210 chars each

    chunks = chunk_pages([Page(None, "\n\n".join(paras))], size=500, overlap=0)

    assert len(chunks) > 1
    assert all(len(c.content) <= 500 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunks_overlap_by_a_little_context():
    text = "\n\n".join(f"Sentence number {i} is here." * 5 for i in range(8))

    chunks = chunk_pages([Page(None, text)], size=300, overlap=60)

    assert len(chunks) > 1
    for before, after in zip(chunks, chunks[1:], strict=False):
        tail_word = before.content.split()[-1]
        assert tail_word in after.content  # context carried into the next chunk


def test_overlong_paragraph_is_split_on_sentences():
    para = " ".join(f"This is sentence {i}." for i in range(100))

    chunks = chunk_pages([Page(None, para)], size=200, overlap=0)

    assert len(chunks) > 5
    assert all(len(c.content) <= 200 for c in chunks)


def test_text_without_punctuation_is_hard_cut_not_dropped():
    chunks = chunk_pages([Page(None, "x" * 1000)], size=300, overlap=0)

    assert "".join(c.content for c in chunks) == "x" * 1000


def test_pages_never_share_a_chunk():
    chunks = chunk_pages([Page(1, "Alpha."), Page(2, "Beta.")])

    assert [(c.content, c.page) for c in chunks] == [("Alpha.", 1), ("Beta.", 2)]
    assert [c.index for c in chunks] == [0, 1]  # indexes are global


def test_blank_input_gives_no_chunks():
    assert chunk_pages([Page(None, "  \n\n  ")]) == []


def test_cutting_a_giant_line_is_quick_and_loses_nothing():
    text = "word," * 400_000  # 2 MB without a single space
    start = time.perf_counter()
    chunks = chunk_pages([Page(None, text)], overlap=0)
    assert time.perf_counter() - start < 1
    assert "".join(c.content for c in chunks) == text
