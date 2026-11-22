"""Command-line interface: `uv run bookrag <command>`."""

from pathlib import Path
from typing import Annotated

import httpx
import typer

from bookrag.config import load_settings
from bookrag.download import DownloadResult, download_books, load_manifest
from bookrag.ingest.epub import parse_epub

app = typer.Typer(help="Question answering over a local library of books.", no_args_is_help=True)

CorpusOption = Annotated[str, typer.Option("--corpus", "-c", help="Corpus name from config.toml.")]
ConfigOption = Annotated[
    Path | None, typer.Option("--config", help="Path to config.toml (default: search upward).")
]


@app.callback()
def main() -> None:
    """Question answering over a local library of books."""
    # An explicit callback keeps commands as subcommands (`bookrag download`)
    # even while there is only one of them.


@app.command()
def download(corpus: CorpusOption = "gutenberg", config: ConfigOption = None) -> None:
    """Download the books listed in a corpus manifest and verify each one."""
    settings = load_settings(config)
    corpus_config = settings.corpus(corpus)
    if corpus_config.manifest is None:
        raise typer.BadParameter(f"corpus {corpus!r} reads a local folder; nothing to download")

    manifest = load_manifest(corpus_config.manifest)
    books_dir = settings.books_dir(corpus)
    typer.echo(f"{len(manifest.books)} books -> {books_dir}")
    try:
        results = download_books(manifest, books_dir, settings.download, on_result=_print_result)
    except httpx.HTTPError as error:
        typer.echo(f"Download failed: {error}\nRe-run later; finished books are kept.", err=True)
        raise typer.Exit(code=1) from error

    failed = [r for r in results if r.problems]
    if failed:
        typer.echo(f"\n{len(failed)} book(s) did not match the manifest; fix their ids.", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"\nAll {len(results)} books downloaded and verified.")


@app.command()
def parse(corpus: CorpusOption = "gutenberg", config: ConfigOption = None) -> None:
    """Parse every EPUB in a corpus into a clean Book JSON file."""
    settings = load_settings(config)
    books_dir = settings.books_dir(corpus)
    parsed_dir = settings.corpus_data_dir(corpus) / "parsed"
    paths = sorted(books_dir.glob("*.epub"))
    if not paths:
        raise typer.BadParameter(f"no .epub files in {books_dir}")

    typer.echo(f"{len(paths)} books -> {parsed_dir}")
    for path in paths:
        book = parse_epub(path, book_id=path.stem)
        book.save(parsed_dir / f"{book.book_id}.json")
        paragraphs = sum(len(ch.paragraphs) for ch in book.chapters)
        typer.echo(
            f"  {book.book_id:>8}  {len(book.chapters):4} chapters  {paragraphs:6} paragraphs  "
            f"{len(book.text):>9,} chars  {book.title[:45]}"
        )


def _print_result(result: DownloadResult) -> None:
    status = "cached" if result.already_present else "downloaded"
    mark = "MISMATCH" if result.problems else "ok"
    typer.echo(f"  [{mark:8}] {result.book.id:>6}  {result.book.title}  ({status})")
    for problem in result.problems:
        typer.echo(f"             {problem}", err=True)
