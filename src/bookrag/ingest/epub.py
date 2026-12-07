"""Parses an EPUB into a Book: chapters split at headings, Gutenberg boilerplate removed.

An EPUB's "spine" lists its XHTML files in reading order. We walk those files'
elements in order: every heading (h1-h4) starts a new chapter, and every
paragraph is added to the current one. File boundaries are ignored, because
they don't line up with chapters (Pride and Prejudice has 61 chapters in 16 files).

The table of contents isn't used for chapters: in Gutenberg EPUBs it also lists
illustration captions and page numbers, so the headings are more reliable.
"""

import posixpath
import re
import warnings
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

from bookrag.ingest.document import Book, BookBuilder, normalize_whitespace
from bookrag.ingest.epub_metadata import find_opf_path, read_epub_metadata

OPF_NS = {"opf": "http://www.idpf.org/2007/opf"}
HEADING_TAGS = {"h1", "h2", "h3", "h4"}

# Elements removed before walking: Project Gutenberg's license header and footer,
# and illustrations with their captions.
REMOVED_SELECTORS = [".pg-boilerplate", "script", "style", "img", ".caption", ".figcenter"]

# Gutenberg marks where each printed page starts: <span class="x-ebookmaker-pageno" title="{53}">.
PAGE_MARKER_CLASS = "x-ebookmaker-pageno"

# Sections that are navigation, not content.
SKIPPED_SECTION_TITLE = re.compile(r"^((table of )?contents|(list of )?illustrations|index)$")

FRONT_MATTER_TITLE = "Front matter"
TITLE_SEPARATOR = " › "

# A sub-section shorter than this is merged into the section before it, when both
# sit under the same parent heading. Some books use sub-headings for margin notes
# (Leviathan has 687 of them); as separate sections they would keep every chunk tiny.
MIN_SUBSECTION_CHARS = 2000


def parse_epub(path: Path, book_id: str) -> Book:
    metadata = read_epub_metadata(path)
    walker = _Walker(book_title=metadata.title)
    with zipfile.ZipFile(path) as epub:
        for document_path in read_spine(epub):
            soup = _parse_xhtml(epub.read(document_path))
            _clean(soup)
            walker.walk(soup.body or soup)

    builder = BookBuilder(book_id, title=metadata.title, author="; ".join(metadata.authors))
    for section in merge_short_subsections(walker.sections, MIN_SUBSECTION_CHARS):
        if not _is_skipped(section):
            builder.add_chapter(
                section.title or FRONT_MATTER_TITLE, section.paragraphs, section.pages
            )
    return builder.build()


def merge_short_subsections(sections: list["Section"], min_chars: int) -> list["Section"]:
    """Fold each short sub-section into the previous section if they share a parent heading.

    The merged section is retitled to the shared parent ("Chapter V" rather than
    "Chapter V › Reason Defined"), since it now covers several sub-sections.
    """
    merged: list[Section] = []
    for section in sections:
        previous = merged[-1] if merged else None
        parent = section.path[:-1]
        if (
            previous is not None
            and parent
            and previous.path[: len(parent)] == parent
            and section.char_count < min_chars
        ):
            previous.paragraphs.extend(section.paragraphs)
            previous.pages.extend(section.pages)
            previous.path = parent
        else:
            merged.append(section)
    return merged


def read_spine(epub: zipfile.ZipFile) -> list[str]:
    """Paths (inside the zip) of the EPUB's XHTML documents, in reading order."""
    opf_path = find_opf_path(epub)
    opf = ElementTree.fromstring(epub.read(opf_path))
    base_dir = posixpath.dirname(opf_path)
    manifest = {item.get("id"): item for item in opf.iterfind(".//opf:manifest/opf:item", OPF_NS)}

    paths = []
    for itemref in opf.iterfind(".//opf:spine/opf:itemref", OPF_NS):
        item = manifest.get(itemref.get("idref"))
        if item is None or "html" not in item.get("media-type", ""):
            continue
        href = unquote(item.get("href", ""))
        paths.append(posixpath.normpath(posixpath.join(base_dir, href)))
    return paths


@dataclass
class Section:
    # Headings from the outermost in, e.g. ["BOOK ONE: 1805", "CHAPTER I"].
    path: list[str]
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int | None] = field(default_factory=list)

    @property
    def title(self) -> str:
        return TITLE_SEPARATOR.join(self.path)

    @property
    def char_count(self) -> int:
        return sum(len(p) for p in self.paragraphs)


class _Walker:
    """Visits elements in reading order, collecting sections and tracking the printed page."""

    def __init__(self, book_title: str) -> None:
        self._book_title = _comparable(book_title)
        self._headings: dict[int, str] = {}
        self._page: int | None = None
        # Text before the first heading goes into an untitled front-matter section.
        self.sections: list[Section] = [Section(path=[])]

    def walk(self, element: Tag) -> None:
        for child in element.children:
            if isinstance(child, Tag):
                self._visit(child)

    def _visit(self, tag: Tag) -> None:
        if tag.name in HEADING_TAGS:
            self._start_section(tag)
        elif tag.name == "p" or _has_class(tag, "stanza"):
            self._add_paragraph(tag)
        elif _has_class(tag, PAGE_MARKER_CLASS):
            self._page = _page_number(tag) or self._page
        else:
            self.walk(tag)

    def _start_section(self, heading: Tag) -> None:
        text = normalize_whitespace(heading.get_text(" "))
        # The book's own title heading would otherwise prefix every chapter title. It is
        # either part of the title or the title plus its author ("On Liberty. By John
        # Stuart Mill.").
        # Compared as whole words: "I." must not match the "i" inside "Frankenstein".
        comparable, title = _comparable(text), self._book_title
        if not text or f" {comparable} " in f" {title} " or comparable.startswith(title + " by "):
            return
        level = int(heading.name[1])
        self._headings = {lvl: t for lvl, t in self._headings.items() if lvl < level}
        self._headings[level] = text
        self.sections.append(Section(path=[self._headings[lvl] for lvl in sorted(self._headings)]))

    def _add_paragraph(self, tag: Tag) -> None:
        # A page marker inside a paragraph means the paragraph started on the
        # previous page, so record the page first, then apply any markers inside.
        page_at_start = self._page
        for marker in tag.find_all(class_=PAGE_MARKER_CLASS):
            self._page = _page_number(marker) or self._page
        # Stanza lines are separate elements, so join them with spaces. Paragraphs
        # are joined without one, so a decorative drop cap (<span>E</span>LIZABETH)
        # stays part of its word.
        text = tag.get_text(" " if _has_class(tag, "stanza") else "")
        section = self.sections[-1]
        section.paragraphs.append(text)
        section.pages.append(page_at_start)


def _parse_xhtml(data: bytes) -> BeautifulSoup:
    # EPUB pages are XHTML. We use the forgiving HTML parser on purpose, because some
    # contain HTML entities (&nbsp;) that a strict XML parser rejects. That makes
    # BeautifulSoup warn, so the warning is silenced for this call only.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        return BeautifulSoup(data, "lxml")


def _clean(soup: BeautifulSoup) -> None:
    for selector in REMOVED_SELECTORS:
        for element in soup.select(selector):
            element.decompose()
    # <br/> has no text, so without this the words on either side would be glued together.
    for br in soup.find_all("br"):
        br.replace_with("\n")


def _page_number(marker: Tag) -> int | None:
    """'{53}' or '[Pg 53]' -> 53. Roman-numeral front-matter pages ('{iv}', '[Pg iv]') give None.

    Those are the two forms in the corpus (Pride and Prejudice and On Liberty).
    """
    title = str(marker.get("title", "")).strip()
    match = re.fullmatch(r"\{(\d+)\}|\[Pg\s*(\d+)\]|(\d+)", title, flags=re.IGNORECASE)
    if not match:
        return None
    return int(next(group for group in match.groups() if group))
    return int(match.group(1)) if match else None


def _has_class(tag: Tag, name: str) -> bool:
    return name in (tag.get("class") or [])


def _is_skipped(section: Section) -> bool:
    return bool(section.path) and bool(SKIPPED_SECTION_TITLE.match(_comparable(section.path[-1])))


def _comparable(text: str) -> str:
    """Lowercase letters, digits and single spaces only, for loose title comparison."""
    cleaned = "".join(c if c.isalnum() else " " for c in text.lower())
    return " ".join(cleaned.split())
