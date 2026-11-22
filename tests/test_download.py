from pathlib import Path

import pytest

from bookrag.download import ManifestBook, check_book, load_manifest
from bookrag.ingest.epub_metadata import EpubMetadata, read_epub_metadata
from tests.epub_factory import make_epub

REPO_ROOT = Path(__file__).resolve().parents[1]


def manifest_book(title: str, author: str) -> ManifestBook:
    return ManifestBook(id=1, title=title, author=author, group="test")


def test_reads_title_and_author_from_opf(tmp_path: Path) -> None:
    metadata = read_epub_metadata(make_epub(tmp_path / "book.epub", documents=[]))

    assert metadata.title == "Frankenstein; Or, The Modern Prometheus"
    assert metadata.authors == ["Shelley, Mary Wollstonecraft"]


def test_matching_book_has_no_problems() -> None:
    actual = EpubMetadata(title="Frankenstein; Or, The Modern Prometheus", authors=["Shelley"])

    assert check_book(manifest_book("Frankenstein", "Shelley"), actual) == []


def test_accents_and_case_are_ignored() -> None:
    actual = EpubMetadata(title="JANE EYRE: An Autobiography", authors=["Brontë, Charlotte"])

    assert check_book(manifest_book("Jane Eyre", "Bronte"), actual) == []


def test_wrong_book_is_reported() -> None:
    actual = EpubMetadata(title="Dracula", authors=["Stoker, Bram"])

    problems = check_book(manifest_book("Frankenstein", "Shelley"), actual)

    assert len(problems) == 2
    assert "title" in problems[0]
    assert "author" in problems[1]


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    entry = '[[books]]\nid = 1\ntitle = "A"\nauthor = "B"\ngroup = "g"\n'
    path = tmp_path / "manifest.toml"
    path.write_text(entry + entry)

    with pytest.raises(ValueError, match="duplicate"):
        load_manifest(path)


def test_repo_manifest_is_valid() -> None:
    manifest = load_manifest(REPO_ROOT / "corpus/gutenberg.toml")

    assert 40 <= len(manifest.books) <= 50
