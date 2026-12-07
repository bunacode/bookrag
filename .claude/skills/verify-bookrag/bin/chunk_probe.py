"""Chunk parsed books from the current run with the real tokenizer and check the chunk rules.

Run through bv so the run's config and HF cache are used:
    bv py RUN_ID chunk-512 .claude/skills/verify-bookrag/bin/chunk_probe.py

Optional env: PROBE_CORPUS (default gutenberg), PROBE_BOOKS (comma-separated ids such as
pg1342,pg2600; default all parsed books), PROBE_MAX_TOKENS / PROBE_OVERLAP (default: config).
Exit code 0 only if every check passes.
"""

import os
import sys

from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from bookrag.chunking import chunk_book
from bookrag.config import load_settings
from bookrag.ingest.document import Book

settings = load_settings()
corpus = os.environ.get("PROBE_CORPUS", "gutenberg")
max_tokens = int(os.environ.get("PROBE_MAX_TOKENS", settings.chunking.max_tokens))
overlap = int(os.environ.get("PROBE_OVERLAP", settings.chunking.overlap_tokens))
parsed = settings.corpus_data_dir(corpus) / "parsed"
wanted = [b for b in os.environ.get("PROBE_BOOKS", "").split(",") if b]
paths = [parsed / f"{b}.json" for b in wanted] if wanted else sorted(parsed.glob("*.json"))
if not paths or not all(p.exists() for p in paths):
    sys.exit(f"missing parsed books in {parsed}; run `bookrag parse --corpus {corpus}` first")

tok = Tokenizer.from_file(hf_hub_download("Qwen/Qwen3-Embedding-0.6B", "tokenizer.json"))
count = lambda text: len(tok.encode(text, add_special_tokens=False).ids)  # noqa: E731

print(f"corpus={corpus} max_tokens={max_tokens} overlap={overlap} books={len(paths)}")
failures = 0
total = 0
for path in paths:
    book = Book.load(path)
    chunks = chunk_book(book, max_tokens, count, overlap)
    total += len(chunks)
    problems = []
    for c in chunks:
        chapter = book.chapters[c.chapter_index]
        if c.text != book.text[c.start : c.end]:
            problems.append(f"{c.chunk_id}: text differs from span")
        if not chapter.start <= c.start < c.end <= chapter.end:
            problems.append(f"{c.chunk_id}: leaves chapter")
        if c.token_count > max_tokens and len(c.text.split()) > 1:
            problems.append(f"{c.chunk_id}: {c.token_count} tokens > {max_tokens}")
    # Merge chunk spans (bridging the 2-character paragraph separator), then require
    # every paragraph to sit wholly inside one merged span.
    merged: list[list[int]] = []
    for s, e in sorted((c.start, c.end) for c in chunks):
        if merged and s <= merged[-1][1] + 2:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    for chapter in book.chapters:
        for p in chapter.paragraphs:
            if not any(s <= p.start and p.end <= e for s, e in merged):
                problems.append(f"paragraph at {p.start} not fully covered")
    sizes = sorted(c.token_count for c in chunks)
    pages = sum(c.page_start is not None for c in chunks)
    print(
        f"{book.book_id:>8} chapters={len(book.chapters):4} chunks={len(chunks):5} "
        f"median={sizes[len(sizes) // 2]:4} max={sizes[-1]:4} with_pages={pages:5} "
        f"problems={len(problems)}  {book.title[:40]}"
    )
    for p in problems[:5]:
        print("    ", p)
    failures += len(problems)

print(f"TOTAL chunks={total} problems={failures}")
sys.exit(1 if failures else 0)
