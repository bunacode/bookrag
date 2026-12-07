"""Command-line interface: `uv run bookrag <command>`."""

import time
from pathlib import Path
from typing import Annotated

import httpx
import typer

from bookrag.bm25 import BM25Index
from bookrag.chunking import Chunk, chunk_book, load_chunks, save_chunks
from bookrag.config import load_settings
from bookrag.dense import DenseIndex, OllamaEmbedder
from bookrag.download import DownloadResult, download_books, load_manifest
from bookrag.ingest.document import Book
from bookrag.ingest.epub import parse_epub
from bookrag.tokens import load_token_counter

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


@app.command()
def chunk(corpus: CorpusOption = "gutenberg", config: ConfigOption = None) -> None:
    """Split every parsed book into chunks of at most [chunking] max_tokens tokens."""
    settings = load_settings(config)
    data_dir = settings.corpus_data_dir(corpus)
    paths = sorted((data_dir / "parsed").glob("*.json"))
    if not paths:
        raise typer.BadParameter(f"no parsed books in {data_dir / 'parsed'}; run `bookrag parse`")

    count_tokens = load_token_counter(settings.models)
    budget = settings.chunking
    typer.echo(f"{len(paths)} books -> {data_dir / 'chunks'}  (max {budget.max_tokens} tokens)")
    total = 0
    for path in paths:
        book = Book.load(path)
        chunks = chunk_book(book, budget.max_tokens, count_tokens, budget.overlap_tokens)
        save_chunks(data_dir / "chunks" / f"{book.book_id}.jsonl", chunks)
        total += len(chunks)
        typer.echo(f"  {book.book_id:>8}  {len(chunks):5} chunks  {book.title[:50]}")
    typer.echo(f"{total:,} chunks in all.")


@app.command()
def index(corpus: CorpusOption = "gutenberg", config: ConfigOption = None) -> None:
    """Build the BM25 keyword index over every chunk of a corpus."""
    data_dir = load_settings(config).corpus_data_dir(corpus)
    chunks = _all_chunks(data_dir)
    BM25Index.build(chunks).save(data_dir / "index" / "bm25")
    typer.echo(f"BM25 index over {len(chunks):,} chunks -> {data_dir / 'index' / 'bm25'}")


@app.command()
def embed(corpus: CorpusOption = "gutenberg", config: ConfigOption = None) -> None:
    """Embed every chunk with the embedding model in Ollama, for search by meaning."""
    settings = load_settings(config)
    data_dir = settings.corpus_data_dir(corpus)
    chunks = _all_chunks(data_dir)
    embedder = OllamaEmbedder(settings.ollama.url, settings.ollama.embedding_model)
    typer.echo(f"embedding {len(chunks):,} chunks with {settings.ollama.embedding_model}")
    start = time.perf_counter()
    DenseIndex.build(chunks, embedder).save(data_dir / "index" / "dense")
    seconds = time.perf_counter() - start
    rate = len(chunks) / seconds
    typer.echo(f"done in {seconds:.0f} s ({rate:.0f} chunks/s) -> {data_dir / 'index' / 'dense'}")


@app.command()
def search(
    query: str,
    k: Annotated[int, typer.Option("-k", help="How many chunks to show.")] = 5,
    method: Annotated[str, typer.Option(help="bm25 (shared words) or dense (meaning).")] = "bm25",
    corpus: CorpusOption = "gutenberg",
    config: ConfigOption = None,
) -> None:
    """Show the chunks a search method ranks highest for a query."""
    settings = load_settings(config)
    data_dir = settings.corpus_data_dir(corpus)
    chunks = {c.chunk_id: c for c in _all_chunks(data_dir)}
    titles = {p.stem: Book.load(p).title for p in (data_dir / "parsed").glob("*.json")}
    if method == "dense":
        embedder = OllamaEmbedder(settings.ollama.url, settings.ollama.embedding_model)
        hits = DenseIndex.load(data_dir / "index" / "dense").search(query, k, embedder)
    elif method == "bm25":
        hits = BM25Index.load(data_dir / "index" / "bm25").search(query, k)
    else:
        raise typer.BadParameter(f"--method must be bm25 or dense, not {method!r}")
    for rank, hit in enumerate(hits, 1):
        c = chunks[hit.chunk_id]
        pages = f", p. {c.page_start}" if c.page_start else ""
        typer.echo(f"{rank}. {hit.score:6.2f}  {titles[c.book_id]} › {c.chapter_title}{pages}")
        typer.echo(f"   {c.text[:160]!r}")


def _all_chunks(data_dir: Path) -> list[Chunk]:
    paths = sorted((data_dir / "chunks").glob("*.jsonl"))
    if not paths:
        raise typer.BadParameter(f"no chunks in {data_dir / 'chunks'}; run `bookrag chunk`")
    return [chunk for path in paths for chunk in load_chunks(path)]


def _print_result(result: DownloadResult) -> None:
    status = "cached" if result.already_present else "downloaded"
    mark = "MISMATCH" if result.problems else "ok"
    typer.echo(f"  [{mark:8}] {result.book.id:>6}  {result.book.title}  ({status})")
    for problem in result.problems:
        typer.echo(f"             {problem}", err=True)
