from pathlib import Path

import pytest

from bookrag.ingest.document import Book
from bookrag.ingest.epub import Section, merge_short_subsections, parse_epub
from tests.epub_factory import make_epub

REPO_ROOT = Path(__file__).resolve().parents[1]
GUTENBERG_BOOKS = REPO_ROOT / "data/gutenberg/books"


def parse(tmp_path: Path, *documents: str) -> Book:
    return parse_epub(make_epub(tmp_path / "book.epub", list(documents)), book_id="test")


def paragraphs(book: Book) -> list[str]:
    return [book.span_text(p.start, p.end) for ch in book.chapters for p in ch.paragraphs]


# --- Structure ---


def test_headings_start_chapters_across_files(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        "<h2>CHAPTER I.</h2><p>One.</p>",
        "<p>Still chapter one.</p><h2>CHAPTER II.</h2><p>Two.</p>",
    )

    assert [ch.title for ch in book.chapters] == ["CHAPTER I.", "CHAPTER II."]
    assert paragraphs(book) == ["One.", "Still chapter one.", "Two."]


def test_nested_headings_become_a_title_path(tmp_path: Path) -> None:
    long_text = "word " * 500
    book = parse(tmp_path, f"<h2>BOOK ONE</h2><h3>CHAPTER I</h3><p>{long_text}</p>")

    # The empty "BOOK ONE" section is dropped; its title lives on in the path.
    assert [ch.title for ch in book.chapters] == ["BOOK ONE › CHAPTER I"]


def test_book_title_heading_is_not_a_chapter(tmp_path: Path) -> None:
    book = parse(tmp_path, "<h1>FRANKENSTEIN</h1><h2>Letter 1</h2><p>To Mrs. Saville.</p>")

    assert [ch.title for ch in book.chapters] == ["Letter 1"]


def test_text_before_first_heading_is_front_matter(tmp_path: Path) -> None:
    book = parse(tmp_path, "<p>Dedication.</p><h2>CHAPTER I.</h2><p>Text.</p>")

    assert book.chapters[0].title == "Front matter"


def test_contents_and_index_are_skipped(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        "<h2>CONTENTS</h2><p>Chapter I ... 1</p>",
        "<h2>CHAPTER I.</h2><p>Text.</p>",
        "<h2>INDEX</h2><p>Apples, 12</p>",
    )

    assert [ch.title for ch in book.chapters] == ["CHAPTER I."]


# --- Cleaning ---


def test_gutenberg_boilerplate_is_removed(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        '<div class="pg-boilerplate" id="pg-header"><p>The Project Gutenberg eBook</p></div>'
        "<h2>CHAPTER I.</h2><p>Text.</p>"
        '<div class="pg-boilerplate" id="pg-footer"><p>*** END OF THE PROJECT GUTENBERG'
        " EBOOK ***</p></div>",
    )

    assert "Gutenberg" not in book.text
    assert paragraphs(book) == ["Text."]


def test_drop_cap_stays_part_of_its_word(tmp_path: Path) -> None:
    book = parse(tmp_path, '<h2>I</h2><p><span class="letra">E</span>LIZABETH passed.</p>')

    assert paragraphs(book) == ["ELIZABETH passed."]


def test_line_breaks_separate_words(tmp_path: Path) -> None:
    book = parse(tmp_path, "<h2>I</h2><p>CHISWICK PRESS:<br/>TOOKS COURT</p>")

    assert paragraphs(book) == ["CHISWICK PRESS: TOOKS COURT"]


def test_illustrations_and_captions_are_removed(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        '<h2><span class="caption">Mrs Bennet.</span> CHAPTER IX.</h2>'
        '<div class="figcenter"><img src="a.jpg"/><p>A picture caption.</p></div>'
        "<p>Text.</p>",
    )

    assert book.chapters[0].title == "CHAPTER IX."
    assert paragraphs(book) == ["Text."]


def test_poem_stanzas_become_paragraphs(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        '<h2>I</h2><div class="poem"><div class="stanza">'
        '<span class="i0">First line,</span><span class="i0">second line.</span>'
        "</div></div>",
    )

    assert paragraphs(book) == ["First line, second line."]


# --- Page numbers ---


def test_paragraph_page_is_the_page_it_starts_on(tmp_path: Path) -> None:
    marker = '<span class="x-ebookmaker-pageno" title="{{{n}}}"><a id="page_{n}"></a></span>'
    book = parse(
        tmp_path,
        f"<h2>I</h2>{marker.format(n=53)}"
        f"<p>Starts on 53 and{marker.format(n=54)} runs onto 54.</p>"
        "<p>Starts on 54.</p>",
    )

    assert [p.page for p in book.chapters[0].paragraphs] == [53, 54]
    assert paragraphs(book)[0] == "Starts on 53 and runs onto 54."


def test_roman_numeral_pages_are_ignored(tmp_path: Path) -> None:
    book = parse(
        tmp_path, '<h2>I</h2><span class="x-ebookmaker-pageno" title="{iv}"></span><p>x</p>'
    )

    assert book.chapters[0].paragraphs[0].page is None


# --- Merging short sub-sections ---


def section(path: list[str], chars: int) -> Section:
    return Section(path=path, paragraphs=["x" * chars], pages=[None])


def test_short_subsections_merge_into_their_chapter() -> None:
    sections = [
        section(["CHAPTER V"], 500),
        section(["CHAPTER V", "Reason Defined"], 300),
        section(["CHAPTER V", "Of Error"], 300),
        section(["CHAPTER VI"], 500),
    ]

    merged = merge_short_subsections(sections, min_chars=2000)

    assert [s.title for s in merged] == ["CHAPTER V", "CHAPTER VI"]
    assert merged[0].char_count == 1100


def test_long_subsections_and_top_level_chapters_stay_separate() -> None:
    sections = [
        section(["CHAPTER I"], 100),
        section(["CHAPTER II"], 100),  # short, but top-level: never merged
        section(["CHAPTER II", "Long Part"], 5000),
    ]

    merged = merge_short_subsections(sections, min_chars=2000)

    assert [s.title for s in merged] == ["CHAPTER I", "CHAPTER II", "CHAPTER II › Long Part"]


# --- Real Gutenberg books (skipped unless `bookrag download` has been run) ---


def real_book(gutenberg_id: int) -> Book:
    path = GUTENBERG_BOOKS / f"pg{gutenberg_id}.epub"
    if not path.exists():
        pytest.skip(f"{path.name} not downloaded")
    return parse_epub(path, book_id=path.stem)


def test_pride_and_prejudice_has_61_numbered_chapters() -> None:
    book = real_book(1342)
    numbered = [ch for ch in book.chapters if ch.title.lower().startswith("chapter")]

    assert len(numbered) == 61
    first_paragraph = numbered[0].paragraphs[0]
    assert book.span_text(first_paragraph.start, first_paragraph.end).startswith(
        "IT is a truth universally acknowledged"
    )
    assert first_paragraph.page == 1


@pytest.mark.parametrize("gutenberg_id", [1342, 2600, 3207, 1661])
def test_no_gutenberg_boilerplate_in_real_books(gutenberg_id: int) -> None:
    book = real_book(gutenberg_id)

    assert "project gutenberg" not in book.text.lower()


def test_bracketed_pg_page_markers_are_read(tmp_path: Path) -> None:
    # On Liberty's EPUB writes its markers as "[Pg 29]" instead of "{29}".
    book = parse(
        tmp_path,
        '<h2>I</h2><span class="x-ebookmaker-pageno" title="[Pg 29]"></span><p>x</p>'
        '<span class="x-ebookmaker-pageno" title="[Pg iv]"></span><p>y</p>',
    )

    assert [p.page for p in book.chapters[0].paragraphs] == [29, 29]


def test_title_heading_with_author_is_not_a_chapter_prefix(tmp_path: Path) -> None:
    book = parse(
        tmp_path,
        "<h1>Frankenstein; Or, The Modern Prometheus. By Mary Shelley.</h1><h2>I.</h2><p>x</p>",
    )

    assert [c.title for c in book.chapters] == ["I."]
