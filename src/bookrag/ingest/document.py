"""The parsed form of a book: one clean text string, with chapters and paragraphs as spans into it.

Every location in the system (paragraphs, chunks, the eval's gold answers) is a
character span [start, end) into `Book.text`. Chunks change when the chunk size
changes; these offsets don't, which is what makes results comparable across
chunk sizes.
"""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

# Paragraphs (and chapters) are joined with a blank line in Book.text.
PARAGRAPH_SEPARATOR = "\n\n"


class Paragraph(BaseModel):
    start: int
    end: int
    # Printed page number, for formats that have pages (PDF). None for EPUB/TXT.
    page: int | None = None


class Chapter(BaseModel):
    index: int
    title: str
    start: int
    end: int
    paragraphs: list[Paragraph]


class Book(BaseModel):
    book_id: str
    title: str
    author: str
    text: str
    chapters: list[Chapter]

    def span_text(self, start: int, end: int) -> str:
        return self.text[start:end]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Book":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class BookBuilder:
    """Assembles a Book chapter by chapter, computing every offset as it goes.

    Parsers only hand over chapter titles and paragraph strings; they never
    compute offsets themselves, so the offsets are correct by construction.
    """

    def __init__(self, book_id: str, title: str, author: str) -> None:
        self._book_id = book_id
        self._title = title
        self._author = author
        self._pieces: list[str] = []
        self._length = 0
        self._chapters: list[Chapter] = []

    def add_chapter(
        self,
        title: str,
        paragraphs: Sequence[str],
        pages: Sequence[int | None] | None = None,
    ) -> None:
        """Add a chapter. Blank paragraphs are dropped; a chapter with no text is skipped."""
        if pages is not None and len(pages) != len(paragraphs):
            raise ValueError("`pages` must have one entry per paragraph")
        page_list = list(pages) if pages is not None else [None] * len(paragraphs)

        added: list[Paragraph] = []
        for raw_text, page in zip(paragraphs, page_list, strict=True):
            text = normalize_whitespace(raw_text)
            if text:
                added.append(self._append_paragraph(text, page))
        if not added:
            return
        self._chapters.append(
            Chapter(
                index=len(self._chapters),
                title=normalize_whitespace(title),
                start=added[0].start,
                end=added[-1].end,
                paragraphs=added,
            )
        )

    def build(self) -> Book:
        return Book(
            book_id=self._book_id,
            title=self._title,
            author=self._author,
            text="".join(self._pieces),
            chapters=self._chapters,
        )

    def _append_paragraph(self, text: str, page: int | None) -> Paragraph:
        if self._pieces:
            self._pieces.append(PARAGRAPH_SEPARATOR)
            self._length += len(PARAGRAPH_SEPARATOR)
        start = self._length
        self._pieces.append(text)
        self._length += len(text)
        return Paragraph(start=start, end=self._length, page=page)


def normalize_whitespace(text: str) -> str:
    """Collapse all runs of whitespace (including newlines) to single spaces.

    This joins lines that were wrapped in the source file. It also flattens the
    line breaks in verse, which is an accepted loss for retrieval.
    """
    return " ".join(text.split())
