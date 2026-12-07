"""Structure-aware chunking: split a book into retrieval units that respect its structure.

The rules, in order of priority:
1. A chunk never crosses a chapter boundary.
2. Whole paragraphs are packed together until the next one would exceed the token budget.
3. A paragraph longer than the budget is split at sentence boundaries;
   a sentence longer than the budget is split at word boundaries.

Every chunk is a span [start, end) into Book.text, so its text is exactly
book.text[start:end], paragraph separators included.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from bookrag.ingest.document import Book, Chapter

# Turns a piece of text into its length in tokens. The real one wraps the
# embedding model's tokenizer; tests use a simple word count.
TokenCounter = Callable[[str], int]


class Chunk(BaseModel):
    chunk_id: str
    book_id: str
    chapter_index: int
    chapter_title: str
    start: int
    end: int
    text: str
    token_count: int
    page_start: int | None = None
    page_end: int | None = None


@dataclass(frozen=True)
class Span:
    start: int
    end: int


def chunk_book(
    book: Book,
    max_tokens: int,
    count_tokens: TokenCounter,
    overlap_tokens: int = 0,
) -> list[Chunk]:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if not 0 <= overlap_tokens < max_tokens:
        raise ValueError("overlap_tokens must be at least 0 and smaller than max_tokens")

    chunks = []
    for chapter in book.chapters:
        units = _chapter_units(book.text, chapter, max_tokens, count_tokens)
        spans = pack_units(book.text, units, max_tokens, overlap_tokens, count_tokens)
        for number, span in enumerate(spans):
            chunks.append(_make_chunk(book, chapter, number, span, count_tokens))
    return chunks


def pack_units(
    text: str,
    units: list[Span],
    max_tokens: int,
    overlap_tokens: int,
    count_tokens: TokenCounter,
) -> list[Span]:
    """Greedily group consecutive units into spans of at most `max_tokens` tokens.

    With overlap, each new span starts with the last units of the previous one,
    up to `overlap_tokens` tokens of them.
    """
    spans: list[Span] = []
    current: list[Span] = []
    for unit in units:
        if current and count_tokens(text[current[0].start : unit.end]) > max_tokens:
            spans.append(Span(current[0].start, current[-1].end))
            current = _overlap_tail(text, current, overlap_tokens, count_tokens)
            # Drop the overlap if it leaves no room for the new unit.
            if current and count_tokens(text[current[0].start : unit.end]) > max_tokens:
                current = []
        current.append(unit)
    if current:
        spans.append(Span(current[0].start, current[-1].end))
    return spans


def sentence_spans(text: str, start: int, end: int) -> list[Span]:
    """Split text[start:end] into sentences, as spans into `text`."""
    spans = []
    sentence_start = start
    for match in _SENTENCE_BOUNDARY.finditer(text, start, end):
        if _is_abbreviation(text, match.start()):
            continue
        sentence_end = match.end("closing")
        spans.append(Span(sentence_start, sentence_end))
        sentence_start = match.end()
    if sentence_start < end:
        spans.append(Span(sentence_start, end))
    return spans


def word_window_spans(
    text: str, start: int, end: int, max_tokens: int, count_tokens: TokenCounter
) -> list[Span]:
    """Split text[start:end] into runs of whole words of at most `max_tokens` tokens.

    A single word longer than the budget becomes its own (oversized) span.
    """
    words = [
        Span(m.start(), m.end()) for m in re.finditer(r"\S+", text[:end]) if m.start() >= start
    ]
    return pack_units(text, words, max_tokens, 0, count_tokens)


# A sentence ends at . ! or ?, optionally followed by closing quotes or brackets,
# then whitespace, then something that can start a sentence.
_SENTENCE_BOUNDARY = re.compile(
    r"(?P<closing>[.!?][\"'”’)\]]*)\s+(?=[\"'“‘(\[]?[A-Z0-9])",
)

# Words that end in a period without ending the sentence ("Mr. Darcy").
_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "st", "sr", "jr", "rev", "col", "capt", "gen", "lt",
    "prof", "esq", "mt", "no", "vol", "ch", "fig", "viz", "vs", "etc", "i.e", "e.g",
}  # fmt: skip


def _is_abbreviation(text: str, period_index: int) -> bool:
    if text[period_index] != ".":
        return False
    word = re.search(r"[\w.]+$", text[max(0, period_index - 10) : period_index])
    if word is None:
        return False
    token = word.group().lower()
    # A single capital letter followed by a period is an initial ("J. Smith").
    is_initial = len(token) == 1 and text[period_index - 1].isupper()
    return token in _ABBREVIATIONS or is_initial


def _chapter_units(
    text: str, chapter: Chapter, max_tokens: int, count_tokens: TokenCounter
) -> list[Span]:
    """The smallest pieces packing works with: paragraphs, or sentences/words of long ones."""
    units: list[Span] = []
    for paragraph in chapter.paragraphs:
        if count_tokens(text[paragraph.start : paragraph.end]) <= max_tokens:
            units.append(Span(paragraph.start, paragraph.end))
            continue
        for sentence in sentence_spans(text, paragraph.start, paragraph.end):
            if count_tokens(text[sentence.start : sentence.end]) <= max_tokens:
                units.append(sentence)
            else:
                units.extend(
                    word_window_spans(text, sentence.start, sentence.end, max_tokens, count_tokens)
                )
    return units


def _overlap_tail(
    text: str, units: list[Span], overlap_tokens: int, count_tokens: TokenCounter
) -> list[Span]:
    tail: list[Span] = []
    for unit in reversed(units):
        if count_tokens(text[unit.start : units[-1].end]) > overlap_tokens:
            break
        tail.insert(0, unit)
    return tail


def _make_chunk(
    book: Book, chapter: Chapter, number: int, span: Span, count_tokens: TokenCounter
) -> Chunk:
    chunk_text = book.text[span.start : span.end]
    pages = [
        p.page
        for p in chapter.paragraphs
        if p.page is not None and p.start < span.end and span.start < p.end
    ]
    return Chunk(
        chunk_id=f"{book.book_id}/{chapter.index:03d}/{number:03d}",
        book_id=book.book_id,
        chapter_index=chapter.index,
        chapter_title=chapter.title,
        start=span.start,
        end=span.end,
        text=chunk_text,
        token_count=count_tokens(chunk_text),
        page_start=min(pages, default=None),
        page_end=max(pages, default=None),
    )


def save_chunks(path: Path, chunks: list[Chunk]) -> None:
    """One chunk per line (JSON Lines), so a book's chunks can be read without the others."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(chunk.model_dump_json() + "\n" for chunk in chunks))


def load_chunks(path: Path) -> list[Chunk]:
    return [Chunk.model_validate_json(line) for line in path.read_text().splitlines()]
