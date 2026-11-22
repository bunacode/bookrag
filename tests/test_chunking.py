import pytest

from bookrag.chunking import Chunk, chunk_book, sentence_spans
from bookrag.ingest.document import Book, BookBuilder


def count_words(text: str) -> int:
    """Stand-in tokenizer: one token per whitespace-separated word."""
    return len(text.split())


def words(n: int, word: str = "word") -> str:
    return " ".join([word] * n)


def make_book(*chapters: list[str], pages: list[list[int]] | None = None) -> Book:
    builder = BookBuilder("book", "Title", "Author")
    for i, paragraphs in enumerate(chapters):
        builder.add_chapter(f"Chapter {i + 1}", paragraphs, pages[i] if pages else None)
    return builder.build()


def covered_characters(chunks: list[Chunk]) -> set[int]:
    return {i for c in chunks for i in range(c.start, c.end)}


# --- Invariants that must hold for any book ---


def test_chunk_text_is_exactly_its_span() -> None:
    book = make_book([words(30), words(30), words(30)], [words(50)])

    for chunk in chunk_book(book, max_tokens=40, count_tokens=count_words):
        assert chunk.text == book.text[chunk.start : chunk.end]


def test_chunks_stay_within_budget() -> None:
    book = make_book([words(30), words(25), words(90), words(5)])

    chunks = chunk_book(book, max_tokens=40, count_tokens=count_words)

    assert all(c.token_count <= 40 for c in chunks)


def test_chunks_never_cross_chapters() -> None:
    book = make_book([words(10), words(10)], [words(10)])

    chunks = chunk_book(book, max_tokens=1000, count_tokens=count_words)

    assert [c.chapter_index for c in chunks] == [0, 1]
    for chunk in chunks:
        chapter = book.chapters[chunk.chapter_index]
        assert chapter.start <= chunk.start and chunk.end <= chapter.end


def test_no_text_is_lost() -> None:
    book = make_book([words(30), words(90), words(7)], [words(41)])
    chunks = chunk_book(book, max_tokens=40, count_tokens=count_words)

    # When a long paragraph is split, the single space between two pieces belongs
    # to neither chunk. That's fine; every non-whitespace character must be covered.
    text_chars = {
        i
        for ch in book.chapters
        for p in ch.paragraphs
        for i in range(p.start, p.end)
        if not book.text[i].isspace()
    }
    assert text_chars <= covered_characters(chunks)


def test_without_overlap_chunks_are_disjoint_and_in_order() -> None:
    book = make_book([words(30), words(30), words(30)])

    chunks = chunk_book(book, max_tokens=40, count_tokens=count_words)

    for previous, current in zip(chunks, chunks[1:], strict=False):
        assert previous.end <= current.start


# --- Packing behaviour ---


def test_small_paragraphs_are_packed_together() -> None:
    book = make_book([words(10), words(10), words(10), words(10)])

    chunks = chunk_book(book, max_tokens=25, count_tokens=count_words)

    # 10 + 10 fit in 25 tokens; adding a third paragraph would not.
    assert [c.token_count for c in chunks] == [20, 20]


def test_long_paragraph_is_split_at_sentences() -> None:
    sentence = words(9) + " end."
    paragraph = " ".join([sentence.capitalize()] * 4)  # four sentences of 10 words
    book = make_book([paragraph])

    chunks = chunk_book(book, max_tokens=25, count_tokens=count_words)

    assert [c.token_count for c in chunks] == [20, 20]
    assert all(c.text.endswith("end.") for c in chunks)


def test_overlong_sentence_is_split_at_words() -> None:
    book = make_book([words(100)])

    chunks = chunk_book(book, max_tokens=30, count_tokens=count_words)

    assert [c.token_count for c in chunks] == [30, 30, 30, 10]


def test_overlap_repeats_the_end_of_the_previous_chunk() -> None:
    paragraphs = [f"P{i} " + words(9) for i in range(5)]  # five 10-word paragraphs
    book = make_book(paragraphs)

    chunks = chunk_book(book, max_tokens=30, count_tokens=count_words, overlap_tokens=10)

    assert chunks[0].text.startswith("P0") and chunks[0].token_count == 30
    # The next chunk starts with the last paragraph of the previous one.
    assert chunks[1].text.startswith("P2")
    assert chunks[1].start < chunks[0].end


def test_chunk_ids_identify_book_chapter_and_position() -> None:
    book = make_book([words(10), words(10)], [words(10)])

    chunks = chunk_book(book, max_tokens=10, count_tokens=count_words)

    assert [c.chunk_id for c in chunks] == ["book/000/000", "book/000/001", "book/001/000"]


def test_chunks_report_page_range() -> None:
    book = make_book([words(10), words(10), words(10)], pages=[[3, 4, 5]])

    chunks = chunk_book(book, max_tokens=20, count_tokens=count_words)

    assert [(c.page_start, c.page_end) for c in chunks] == [(3, 4), (5, 5)]


def test_epub_chunks_have_no_pages() -> None:
    chunk = chunk_book(make_book([words(5)]), max_tokens=10, count_tokens=count_words)[0]

    assert chunk.page_start is None and chunk.page_end is None


@pytest.mark.parametrize(("max_tokens", "overlap"), [(0, 0), (10, 10), (10, -1)])
def test_invalid_settings_are_rejected(max_tokens: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_book(make_book([words(5)]), max_tokens, count_words, overlap)


# --- Sentence splitting ---


def split(text: str) -> list[str]:
    return [text[s.start : s.end] for s in sentence_spans(text, 0, len(text))]


def test_splits_on_terminal_punctuation() -> None:
    assert split("It rained. Was it cold? Yes! Very.") == [
        "It rained.",
        "Was it cold?",
        "Yes!",
        "Very.",
    ]


def test_closing_quote_stays_with_its_sentence() -> None:
    assert split('"I shall go." She left.') == ['"I shall go."', "She left."]


def test_abbreviations_and_initials_do_not_end_sentences() -> None:
    text = "Mr. Darcy met Dr. Jones and J. Smith. They talked."

    assert split(text) == ["Mr. Darcy met Dr. Jones and J. Smith.", "They talked."]


def test_lowercase_continuation_is_not_a_new_sentence() -> None:
    assert split("He said so. and then left.") == ["He said so. and then left."]
