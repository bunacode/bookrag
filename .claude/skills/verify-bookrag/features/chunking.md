# Chunk parsed books

`bookrag chunk` splits each parsed book into retrieval chunks of at most `[chunking] max_tokens` Qwen3-Embedding tokens (512) and writes one JSON-lines file per book to `data/<corpus>/chunks/`. It packs whole paragraphs, never crosses a chapter, and splits oversized paragraphs at sentences and then words. Each chunk is a range into the book text with its chapter and printed pages.

## Sub-features

- `chunk-cli` runs the real command for a corpus and prints one line per book plus a total.
- `chunk-budget` keeps every chunk at or under the budget (unless it's a single word longer than the budget).
- `chunk-spans` makes each chunk's text exactly `book.text[start:end]`, inside its chapter.
- `chunk-coverage` puts every paragraph fully in some chunk, so no text is lost.
- `chunk-pages` gives chunks the printed page range of their paragraphs where the book has pages.
- `chunk-overlap` repeats the end of the previous chunk when `overlap_tokens > 0`.

## How to get to it (user POV)

- CLI: `uv run bookrag chunk [--corpus NAME]`, after `bookrag parse`.
- Python: `chunk_book(Book.load(path), max_tokens, count_tokens, overlap_tokens)`, with `load_token_counter(settings.models)` from `bookrag.tokens`.

## Driving it with bv

Preconditions:

- The `parse` feature has run in this run for the corpus you chunk.
- Doctor reports the tokenizer cached. The run config's `[models] cache_dir` points at the repo's cache, so this works offline.

- **Command, one book.** After the `mini` download and parse, run `$B cli $RUN mini-chunk -- chunk --corpus mini`. Exit 0, `pg46     89 chunks`, `89 chunks in all.`, and `data/mini/chunks/pg46.jsonl` exists in the run.
- **Rules on real books.** Run `PROBE_BOOKS=pg1342,pg34901 $B py $RUN chunk-512 .claude/skills/verify-bookrag/bin/chunk_probe.py` on a seeded, parsed `gutenberg` corpus. Exit 0 and `problems=0`.
- **Small budget.** Run `PROBE_BOOKS=pg1342 PROBE_MAX_TOKENS=256 $B py $RUN chunk-256 .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `problems=0`, max at or under 256, and about twice as many chunks as at 512.
- **Overlap.** Run `PROBE_BOOKS=pg1342 PROBE_OVERLAP=64 $B py $RUN chunk-overlap .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `problems=0`, and more chunks than without overlap.

## Gotchas

- The whole 43-book corpus takes about 55 s per budget, because the chunker re-encodes the growing chunk for every paragraph. Prove on `mini` or on named books.
- Pride and Prejudice and On Liberty are the only books with printed pages (`with_pages` > 0). On Liberty has them since commit 051fad5.
- Chunk counts change whenever the parser changes, and that alone isn't a failure. `problems=0` is the invariant.
