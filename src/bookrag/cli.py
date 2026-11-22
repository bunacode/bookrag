"""Command-line interface: `uv run bookrag <command>`."""

from pathlib import Path
from typing import Annotated

import httpx
import typer

from bookrag.config import load_settings
from bookrag.download import DownloadResult, download_books, load_manifest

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


def _print_result(result: DownloadResult) -> None:
    status = "cached" if result.already_present else "downloaded"
    mark = "MISMATCH" if result.problems else "ok"
    typer.echo(f"  [{mark:8}] {result.book.id:>6}  {result.book.title}  ({status})")
    for problem in result.problems:
        typer.echo(f"             {problem}", err=True)
