"""Checks the ingestion pipeline on the whole Gutenberg corpus and times it.

Run from the repo root after `bookrag download`:

    HF_HOME=data/hf uv run python scripts/verify_ingest.py

It works offline. The Qwen3-Embedding tokenizer must already be in the Hugging Face
cache. Results go to results/ingest_verification.json and a summary is printed.
"""

import json
import statistics
import sys
import time
import zipfile
from pathlib import Path

from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from bookrag.chunking import Chunk, chunk_book
from bookrag.config import load_settings
from bookrag.download import check_book, load_manifest
from bookrag.ingest.document import PARAGRAPH_SEPARATOR, Book
from bookrag.ingest.epub import _clean, _parse_xhtml, parse_epub, read_spine
from bookrag.ingest.epub_metadata import read_epub_metadata

CORPUS = "gutenberg"
TOKENIZER_REPO = "Qwen/Qwen3-Embedding-0.6B"
PARSE_RUNS = 3
BUDGETS = [256, 512, 1024]
OVERLAP_CHECK = (512, 64)  # (max_tokens, overlap_tokens)


def main() -> None:
    settings = load_settings()
    manifest = load_manifest(settings.corpus(CORPUS).manifest)
    books_dir = settings.books_dir(CORPUS)
    paths = {b.id: books_dir / f"pg{b.id}.epub" for b in manifest.books}

    report = {
        "machine": _machine(),
        "metadata": check_metadata(manifest, paths),
        "parse": check_parsing(paths),
    }
    books = report["parse"].pop("_books")
    report["coverage"] = check_coverage(paths, books)

    tokenizer = Tokenizer.from_file(hf_hub_download(TOKENIZER_REPO, "tokenizer.json"))
    report["tokenizer"] = check_tokenizer(tokenizer, books)
    report["chunking"] = check_chunking(tokenizer, books)

    out = Path("results/ingest_verification.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "parse"}, indent=1)[:4000])
    print(f"\nwrote {out}")


def check_metadata(manifest, paths) -> dict:
    """Rerun the downloader's title/author check on the files already on disk."""
    problems = {
        b.id: p for b in manifest.books if (p := check_book(b, read_epub_metadata(paths[b.id])))
    }
    return {"books": len(manifest.books), "mismatches": problems}


def check_parsing(paths) -> dict:
    times = {book_id: [] for book_id in paths}
    books: dict[int, Book] = {}
    for _ in range(PARSE_RUNS):
        for book_id, path in paths.items():
            start = time.perf_counter()
            books[book_id] = parse_epub(path, book_id=path.stem)
            times[book_id].append(time.perf_counter() - start)

    per_book = []
    violations = []
    for book_id, book in books.items():
        violations += [f"{book_id}: {v}" for v in span_violations(book)]
        per_book.append(
            {
                "id": book_id,
                "title": book.title,
                "chapters": len(book.chapters),
                "paragraphs": sum(len(c.paragraphs) for c in book.chapters),
                "chars": len(book.text),
                "pages_known": _share_with_pages(book),
                "parse_s_median": statistics.median(times[book_id]),
                "parse_s_min": min(times[book_id]),
                "parse_s_max": max(times[book_id]),
            }
        )
    totals = [sum(run) for run in zip(*times.values(), strict=True)]
    return {
        "runs": PARSE_RUNS,
        "total_s_per_run": totals,
        "span_violations": violations,
        "books": per_book,
        "_books": books,
    }


def span_violations(book: Book) -> list[str]:
    """Everything the document model promises about offsets, checked on a real book."""
    problems = []
    previous_end = None
    for chapter in book.chapters:
        paragraphs = chapter.paragraphs
        if chapter.start != paragraphs[0].start or chapter.end != paragraphs[-1].end:
            problems.append(f"chapter {chapter.index} bounds differ from its paragraphs")
        for p in paragraphs:
            text = book.text[p.start : p.end]
            if not text or text != text.strip() or PARAGRAPH_SEPARATOR in text:
                problems.append(f"paragraph at {p.start} is not one clean paragraph")
            gap = book.text[previous_end : p.start] if previous_end is not None else None
            if gap is not None and gap != PARAGRAPH_SEPARATOR:
                problems.append(f"gap before {p.start} is not exactly one separator")
            previous_end = p.end
    if previous_end != len(book.text):
        problems.append("text does not end at the last paragraph")
    return problems


def check_coverage(paths, books) -> dict:
    """Share of the cleaned EPUB's visible letters and digits that made it into Book.text."""
    ratios = {}
    for book_id, path in paths.items():
        visible = 0
        with zipfile.ZipFile(path) as epub:
            for doc in read_spine(epub):
                soup = _parse_xhtml(epub.read(doc))
                _clean(soup)
                visible += _alnum(soup.get_text())
        ratios[book_id] = _alnum(books[book_id].text) / visible
    values = sorted(ratios.values())
    return {
        "min": values[0],
        "median": statistics.median(values),
        "max": values[-1],
        "lowest": sorted(ratios.items(), key=lambda kv: kv[1])[:5],
    }


def check_tokenizer(tokenizer: Tokenizer, books) -> dict:
    texts = [b.text for b in books.values()]
    chars = sum(len(t) for t in texts)
    start = time.perf_counter()
    encodings = tokenizer.encode_batch(texts, add_special_tokens=False)
    seconds = time.perf_counter() - start
    tokens = sum(len(e.ids) for e in encodings)
    sample = tokenizer.encode("It is a truth universally acknowledged", add_special_tokens=False)
    return {
        "vocab_size": tokenizer.get_vocab_size(),
        "corpus_chars": chars,
        "corpus_tokens": tokens,
        "chars_per_token": chars / tokens,
        "encode_batch_s": seconds,
        "sample_tokens": sample.tokens,
    }


def check_chunking(tokenizer: Tokenizer, books) -> list[dict]:
    calls = 0

    def count_tokens(text: str) -> int:
        nonlocal calls
        calls += 1
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    configs = [(b, 0) for b in BUDGETS] + [OVERLAP_CHECK]
    results = []
    for max_tokens, overlap in configs:
        calls = 0
        start = time.perf_counter()
        chunks = {
            book_id: chunk_book(book, max_tokens, count_tokens, overlap)
            for book_id, book in books.items()
        }
        seconds = time.perf_counter() - start
        results.append(summarize_chunks(books, chunks, max_tokens, overlap, seconds, calls))
    return results


def summarize_chunks(books, chunks, max_tokens, overlap, seconds, calls) -> dict:
    sizes = sorted(c.token_count for cs in chunks.values() for c in cs)
    violations = []
    over_budget = []
    for book_id, book in books.items():
        violations += [f"{book_id}: {v}" for v in chunk_violations(book, chunks[book_id], overlap)]
        over_budget += [c.chunk_id for c in chunks[book_id] if c.token_count > max_tokens]
    oversized_single_words = [
        cid for cid in over_budget
        if len(next(c for cs in chunks.values() for c in cs if c.chunk_id == cid).text.split()) == 1
    ]  # fmt: skip
    return {
        "max_tokens": max_tokens,
        "overlap_tokens": overlap,
        "chunks": len(sizes),
        "tokens_p10": _pct(sizes, 10),
        "tokens_median": _pct(sizes, 50),
        "tokens_p90": _pct(sizes, 90),
        "tokens_max": sizes[-1],
        "share_over_half_budget": sum(s > max_tokens / 2 for s in sizes) / len(sizes),
        "over_budget": len(over_budget),
        "over_budget_single_words": len(oversized_single_words),
        "violations": violations,
        "seconds": seconds,
        "tokenizer_calls": calls,
        "histogram": _histogram(sizes, max_tokens),
    }


def chunk_violations(book: Book, chunks: list[Chunk], overlap: int) -> list[str]:
    problems = []
    for c in chunks:
        chapter = book.chapters[c.chapter_index]
        if c.text != book.text[c.start : c.end]:
            problems.append(f"{c.chunk_id} text differs from its span")
        if not chapter.start <= c.start < c.end <= chapter.end:
            problems.append(f"{c.chunk_id} leaves its chapter")
    if overlap == 0:
        for a, b in zip(chunks, chunks[1:], strict=False):
            if b.start < a.end:
                problems.append(f"{b.chunk_id} overlaps {a.chunk_id}")
    covered = _union((c.start, c.end) for c in chunks)
    for chapter in book.chapters:
        for p in chapter.paragraphs:
            if not _inside(p.start, p.end, covered):
                problems.append(f"paragraph at {p.start} is not fully covered")
    return problems


def _union(spans) -> list[tuple[int, int]]:
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + len(PARAGRAPH_SEPARATOR):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [tuple(m) for m in merged]


def _inside(start: int, end: int, spans) -> bool:
    return any(s <= start and end <= e for s, e in spans)


def _histogram(sizes: list[int], max_tokens: int, bins: int = 16) -> list[int]:
    width = max_tokens / bins
    counts = [0] * (bins + 1)  # last bin: over budget
    for s in sizes:
        counts[min(int(s // width), bins - 1) if s <= max_tokens else bins] += 1
    return counts


def _pct(sorted_values: list[int], q: int) -> int:
    return sorted_values[min(len(sorted_values) - 1, len(sorted_values) * q // 100)]


def _alnum(text: str) -> int:
    return sum(c.isalnum() for c in text)


def _share_with_pages(book: Book) -> float:
    paragraphs = [p for c in book.chapters for p in c.paragraphs]
    return sum(p.page is not None for p in paragraphs) / len(paragraphs)


def _machine() -> dict:
    import platform

    cpu = next(
        (line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
         if line.startswith("model name")),
        platform.processor(),
    )  # fmt: skip
    return {"cpu": cpu, "python": sys.version.split()[0]}


if __name__ == "__main__":
    main()
