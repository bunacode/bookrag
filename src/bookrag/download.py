"""Downloads the books listed in a corpus manifest and checks each one is the book we expect."""

import time
import tomllib
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
from pydantic import BaseModel

from bookrag.config import DownloadConfig
from bookrag.ingest.epub_metadata import EpubMetadata, read_epub_metadata


class ManifestBook(BaseModel):
    id: int
    title: str
    author: str
    group: str


class Manifest(BaseModel):
    books: list[ManifestBook]


@dataclass(frozen=True)
class DownloadResult:
    book: ManifestBook
    path: Path
    already_present: bool
    problems: list[str]


def load_manifest(path: Path) -> Manifest:
    with path.open("rb") as f:
        manifest = Manifest.model_validate(tomllib.load(f))
    ids = [book.id for book in manifest.books]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate book ids in {path}: {duplicates}")
    return manifest


def book_filename(book: ManifestBook) -> str:
    return f"pg{book.id}.epub"


def download_books(
    manifest: Manifest,
    dest_dir: Path,
    config: DownloadConfig,
    on_result: Callable[[DownloadResult], None] = lambda _: None,
) -> list[DownloadResult]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    results = []
    headers = {"User-Agent": config.user_agent}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=60) as client:
        for book in manifest.books:
            path = dest_dir / book_filename(book)
            already_present = path.exists()
            if not already_present:
                _download(client, config.url_template.format(id=book.id), path)
                time.sleep(config.delay_seconds)
            result = DownloadResult(
                book=book,
                path=path,
                already_present=already_present,
                problems=check_book(book, read_epub_metadata(path)),
            )
            on_result(result)
            results.append(result)
    return results


def check_book(expected: ManifestBook, actual: EpubMetadata) -> list[str]:
    """Return human-readable mismatches between the manifest entry and the EPUB's metadata."""
    problems = []
    if not _title_matches(expected.title, actual.title):
        problems.append(f"title: expected {expected.title!r}, EPUB says {actual.title!r}")
    if not any(_normalize(expected.author) in _normalize(a) for a in actual.authors):
        problems.append(f"author: expected {expected.author!r}, EPUB says {actual.authors!r}")
    return problems


def _title_matches(expected: str, actual: str) -> bool:
    # Gutenberg titles often carry subtitles ("Frankenstein; Or, The Modern Prometheus"),
    # so the expected title only has to appear somewhere in the actual one.
    return _normalize(expected) in _normalize(actual)


def _normalize(text: str) -> str:
    """Lowercase, strip accents and punctuation, collapse whitespace: 'Brontë' -> 'bronte'."""
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    cleaned = "".join(c if c.isalnum() else " " for c in letters.lower())
    return " ".join(cleaned.split())


def _download(client: httpx.Client, url: str, path: Path) -> None:
    response = client.get(url)
    response.raise_for_status()
    # Write to a temporary name first so an interrupted download never looks complete.
    partial = path.with_suffix(path.suffix + ".part")
    partial.write_bytes(response.content)
    partial.rename(path)
