from pathlib import Path

import pytest

from bookrag.ingest.document import PARAGRAPH_SEPARATOR, Book, BookBuilder


def two_chapter_book() -> Book:
    builder = BookBuilder("test-book", "A Test Book", "Some Author")
    builder.add_chapter("Chapter One", ["First paragraph.", "Second\nparagraph,  wrapped."])
    builder.add_chapter("Chapter Two", ["Third paragraph."])
    return builder.build()


def test_paragraph_spans_point_at_their_text() -> None:
    book = two_chapter_book()
    texts = [book.span_text(p.start, p.end) for ch in book.chapters for p in ch.paragraphs]

    assert texts == ["First paragraph.", "Second paragraph, wrapped.", "Third paragraph."]


def test_book_text_is_paragraphs_joined_by_separator() -> None:
    book = two_chapter_book()

    expected = PARAGRAPH_SEPARATOR.join(
        ["First paragraph.", "Second paragraph, wrapped.", "Third paragraph."]
    )
    assert book.text == expected


def test_chapter_span_covers_its_paragraphs() -> None:
    book = two_chapter_book()
    first, second = book.chapters

    assert book.span_text(first.start, first.end).startswith("First paragraph.")
    assert book.span_text(first.start, first.end).endswith("wrapped.")
    assert first.end < second.start
    assert [ch.index for ch in book.chapters] == [0, 1]


def test_blank_paragraphs_and_empty_chapters_are_dropped() -> None:
    builder = BookBuilder("b", "T", "A")
    builder.add_chapter("Empty", ["   ", "\n"])
    builder.add_chapter("Real", ["", "Text."])
    book = builder.build()

    assert [ch.title for ch in book.chapters] == ["Real"]
    assert book.chapters[0].index == 0
    assert book.text == "Text."


def test_pages_are_kept_per_paragraph() -> None:
    builder = BookBuilder("b", "T", "A")
    builder.add_chapter("Ch", ["On page 4.", "On page 5."], pages=[4, 5])

    assert [p.page for p in builder.build().chapters[0].paragraphs] == [4, 5]


def test_pages_must_match_paragraph_count() -> None:
    builder = BookBuilder("b", "T", "A")

    with pytest.raises(ValueError, match="one entry per paragraph"):
        builder.add_chapter("Ch", ["One.", "Two."], pages=[1])


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    book = two_chapter_book()
    path = tmp_path / "parsed" / "book.json"

    book.save(path)

    assert Book.load(path) == book
