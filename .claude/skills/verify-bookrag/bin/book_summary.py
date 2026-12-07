"""Read the Book JSON files `bookrag parse` wrote in this run and print what is in them.

Run through bv (from the repo root):
    PROBE_BOOKS=pg1342 bv py RUN_ID parsed-pp .claude/skills/verify-bookrag/bin/book_summary.py
Env: PROBE_CORPUS (default gutenberg), PROBE_BOOKS (comma-separated ids; default all).
Exit code 1 if a file is missing or a paragraph span is not clean.
"""

import os
import sys

from bookrag.config import load_settings
from bookrag.ingest.document import PARAGRAPH_SEPARATOR, Book

settings = load_settings()
corpus = os.environ.get("PROBE_CORPUS", "gutenberg")
parsed = settings.corpus_data_dir(corpus) / "parsed"
wanted = [b for b in os.environ.get("PROBE_BOOKS", "").split(",") if b]
paths = [parsed / f"{b}.json" for b in wanted] if wanted else sorted(parsed.glob("*.json"))
missing = [p for p in paths if not p.exists()]
if not paths or missing:
    sys.exit(f"missing parsed books in {parsed}: {[p.name for p in missing] or 'none found'}")

bad = 0
for path in paths:
    book = Book.load(path)
    paragraphs = [p for c in book.chapters for p in c.paragraphs]
    texts = [book.text[p.start : p.end] for p in paragraphs]
    dirty = [t for t in texts if not t or t != t.strip() or PARAGRAPH_SEPARATOR in t]
    with_pages = sum(p.page is not None for p in paragraphs)
    bad += len(dirty)
    print(f"{path.name}: {book.title!r} by {book.author!r}")
    print(
        f"  chapters={len(book.chapters)} paragraphs={len(paragraphs)} chars={len(book.text):,} "
        f"paragraphs_with_page={with_pages} dirty_spans={len(dirty)}"
    )
    print(f"  first chapters: {[c.title for c in book.chapters[:4]]}")
    print(f"  opening: {book.text[:120]!r}")
sys.exit(1 if bad else 0)
