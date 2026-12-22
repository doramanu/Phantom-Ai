import pytest

from app.services.guides.compare import (
    MAX_PASSAGE_CHARS,
    Passage,
    compare,
    split_passages,
    word_changes,
)
from app.services.rag.extract import Page


def cut(text, filename="guide.md"):
    return [p.text for p in split_passages(filename, [Page(None, text)])]


def changes(old, new):
    result = compare(
        split_passages("g.md", [Page(None, old)]),
        split_passages("g.md", [Page(None, new)]),
    )
    return [
        (c.kind, c.before and c.before.text, c.after and c.after.text)
        for c in result.changes
    ]


def test_markdown_is_cut_into_headings_paragraphs_items_and_code():
    text = (
        "# Retries\nFailed requests\nare retried.\n\n- one\n  more\n- two\n"
        "1. first\n\n```python\n# not a heading\n\nx = 1\n```\nAfter.\n"
    )
    assert cut(text) == [
        "# Retries",
        "Failed requests\nare retried.",
        "- one\n  more",
        "- two",
        "1. first",
        "```python\n# not a heading\n\nx = 1\n```",
        "After.",
    ]


def test_pdf_is_cut_into_sentences_and_keeps_pages():
    pages = [Page(1, "One is\nhere. Two."), Page(2, "Three.")]
    assert split_passages("a.pdf", pages) == [
        Passage("One is here.", 1),
        Passage("Two.", 1),
        Passage("Three.", 2),
    ]


def test_word_file_paragraphs_are_lines():
    assert cut("First.\nSecond.\n", "a.docx") == ["First.", "Second."]


def test_no_passage_is_too_long_and_nothing_is_lost():
    text = "word " * 3000 + "\n\n```\n" + "code line\n" * 900 + "```"
    parts = cut(text)
    assert max(map(len, parts)) <= MAX_PASSAGE_CHARS
    assert "".join("".join(parts).split()) == "".join(text.split())


def test_small_edit_is_shown_as_an_edit():
    old = "Intro text.\n\nFailed requests are retried 3 times."
    new = "Intro text.\n\nFailed requests are retried 5 times."
    assert changes(old, new) == [
        (
            "edited",
            "Failed requests are retried 3 times.",
            "Failed requests are retried 5 times.",
        )
    ]


def test_added_and_removed_passages_come_in_reading_order():
    old = "Alpha beta gamma.\n\nOld rule about cookies."
    new = "Payment requests never retry.\n\nAlpha beta gamma."
    assert changes(old, new) == [
        ("added", None, "Payment requests never retry."),
        ("removed", "Old rule about cookies.", None),
    ]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("One two.\n\nThree four.", "Three four.\n\nOne two."),  # moved
        ("One two three.", "One two\nthree."),  # wrapped differently
        ("Same.\r\n\r\nText.", "Same.\n\nText.\n"),  # Windows line ends
    ],
)
def test_layout_changes_are_not_content_changes(old, new):
    assert changes(old, new) == []


def test_indentation_counts_as_a_change_in_code():
    assert len(changes("```\nif a:\n  b\n```", "```\nif a:\nb\n```")) == 1


def test_a_repeated_passage_removed_once_is_noticed():
    assert changes("Note this.\n\nNote this.", "Note this.") == [
        ("removed", "Note this.", None)
    ]


def test_each_old_passage_is_paired_at_most_once():
    old = "The limit is 10 files."
    new = "The limit is 20 files.\n\nThe limit is 30 files."
    assert sorted(c[0] for c in changes(old, new)) == ["added", "edited"]


def test_empty_versions_and_huge_rewrites_are_handled():
    assert compare([], []).changes == []
    old = [Passage(f"old text {i}") for i in range(3000)]
    new = [Passage(f"new text {i}") for i in range(3000)]
    assert len(compare(old, new).changes) == 6000  # not paired, but nothing lost


def test_word_changes_rebuild_both_versions():
    before, after = "retried 3 times, then fail", "retried 5 times, then give up"
    pieces = word_changes(before, after)

    def join(skip):
        return " ".join("".join(p["text"] for p in pieces if p["op"] != skip).split())

    assert (join("added"), join("removed")) == (before, after)
    assert {"op": "removed", "text": "3 "} in pieces


def test_removed_last_words_do_not_stick_to_the_word_before():
    pieces = word_changes("It works. Not here.", "It works.")
    assert "".join(p["text"] for p in pieces) == "It works. Not here."
