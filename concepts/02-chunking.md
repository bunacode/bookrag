# Chunking

Search doesn't return whole books or whole chapters; it returns chunks. A chunk should be
about one thing, so that its vector (or its word counts) isn't diluted by everything else in
a long chapter. It should also be long enough to hold a complete thought, and short enough
that several chunks fit in the language model's prompt next to the question.

bookrag uses chunks of at most 512 Qwen tokens. The 43 books make 17,355 chunks. Eight of
them (the number the question page passes to Gemma) come to about 4,000 tokens.

## How bookrag cuts a book

- Chunks never cross a chapter boundary. A chapter change is a change of subject.
- Whole paragraphs are packed into a chunk until the next one wouldn't fit. Paragraphs are
  the author's own units of thought, so splitting there loses the least.
- A paragraph longer than the budget is split at sentence ends, and a sentence longer than
  the budget at word boundaries. The sentence splitter knows about abbreviations like
  "Mr." and keeps a closing quote with its sentence.
- Optionally, each chunk can start with the last paragraphs or sentences of the previous
  one, up to `overlap_tokens` (in `config.toml`; 0 by default), so an answer that straddles a boundary
  appears whole in at least one chunk.

## Chunks are spans, not copies

Each chunk is stored as a character range `[start, end)` into the book's full text, plus
its chapter, token count and printed pages. Its text is always exactly
`book.text[start:end]`. Two things follow:

- An answer can cite book, chapter and page from the chunk alone.
- The evaluation set (M3) will store the answer to each question as a character range in
  the book, not as a chunk id. Chunk ids change whenever the chunk size changes; character
  ranges don't. So the same questions can score 256-, 512- and 1,024-token chunks fairly.

## In bookrag

`chunk_book` and `pack_units` in `src/bookrag/chunking.py`; `uv run bookrag chunk` writes
one JSON-lines file per book to `data/gutenberg/chunks/`. It takes about 55 seconds for the
whole corpus, mostly spent re-counting tokens as each chunk grows.
