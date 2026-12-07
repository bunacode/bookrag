# Chunk parsed books

The chunker splits each parsed book into retrieval chunks of at most `max_tokens` Qwen3-Embedding tokens (512 in config). It packs whole paragraphs, never crosses a chapter, and splits oversized paragraphs at sentences and then words. Each chunk is a range into the book text with its chapter and printed pages. There is no `bookrag chunk` command yet, so the user path is calling `chunk_book` on books that `bookrag parse` wrote.

## Sub-features

- `chunk-budget` keeps every chunk at or under the budget (unless it's a single word longer than the budget).
- `chunk-spans` makes each chunk's text exactly `book.text[start:end]`, inside its chapter.
- `chunk-coverage` puts every paragraph fully in some chunk, so no text is lost.
- `chunk-pages` gives chunks the printed page range of their paragraphs where the book has pages.
- `chunk-overlap` repeats the end of the previous chunk when `overlap_tokens > 0`.

## How to get to it (user POV)

- Python: `chunk_book(Book.load(path), max_tokens, count_tokens, overlap_tokens)` from `bookrag.chunking`, with a token counter from the Qwen3-Embedding tokenizer.

## Driving it with bv

Preconditions:

- The `parse` feature has run in this run (`RUN_DIR/data/gutenberg/parsed/` has the books you name).
- Doctor reports the tokenizer cached, or you prefix commands with `HF_HUB_OFFLINE=0` once.

- **Default budget.** Run `PROBE_BOOKS=pg1342,pg34901 $B py $RUN chunk-512 .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `TOTAL chunks=525 problems=0`. Pride and Prejudice has `chunks=  377 … max= 512 with_pages=  362`.
- **Small budget.** Run `PROBE_BOOKS=pg1342 PROBE_MAX_TOKENS=256 $B py $RUN chunk-256 .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `problems=0`, max at or under 256, and about twice as many chunks as at 512.
- **Overlap.** Run `PROBE_BOOKS=pg1342 PROBE_OVERLAP=64 $B py $RUN chunk-overlap .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `problems=0`, and more chunks than without overlap.
- **Long book.** Run `PROBE_BOOKS=pg2600 $B py $RUN chunk-war-and-peace .claude/skills/verify-bookrag/bin/chunk_probe.py`. Exit 0, `problems=0` (this takes several seconds).

## Gotchas

- `config.toml`'s `[chunking]` values aren't read by any CLI command yet. The probe reads them from the run config. Wiring the Qwen counter into the package is an open M1 task, and once it's done this file should drive the real command.
- `with_pages=0` for every book except Pride and Prejudice is current behaviour (see `parse.md`).
- The chunker re-encodes the growing chunk for every paragraph. The whole corpus takes about a minute per budget, so prove on named books.
- The probe's expected counts were measured at commit 5fd69f9. If the parser changes, chunk counts change with it, and that alone isn't a failure. `problems=0` is the invariant.
