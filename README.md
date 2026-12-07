# bookrag

Question answering over a local library of books, built as a measured engineering
project rather than a demo. Every retrieval and answering choice is compared against
a baseline on a fixed evaluation set, and one command reproduces all the numbers.

Each underlying concept (tokens, BM25, embeddings, attention, reranking, ...) also
gets a short explanation in `concepts/` and a from-scratch version in `learn/`,
tested against the real library it stands in for.

> Status: M1 (ingestion) is mostly done. The corpus downloader, EPUB parser, document
> model and structure-aware chunker work and are tested. Indexing, retrieval and the eval
> harness come next, and results tables will appear here once the eval harness lands.

## Quick start

```bash
uv sync                      # install pinned dependencies (Python 3.12 is fetched if needed)
uv run bookrag download      # fetch the public-domain Gutenberg corpus into data/
uv run pytest                # run the tests
```

To ask Gemma about a single chapter in the browser (needs `bookrag parse` and a running
Ollama server with `gemma4:12b-it-qat`), run `uv run python scripts/chapter_chat/server.py`
and open http://localhost:8765. This puts the whole chapter in the prompt. It's a
preview, and the retrieval pipeline from M2 onward will be compared against it.

## Using your own books

Add a private corpus in `config.local.toml` (gitignored):

```toml
[corpora.private]
source_dir = "~/books"
```

Then pass `--corpus private` to any command. Everything generated for it (parsed text,
indexes, API outputs) stays under `data/private/`, which is never committed. Only
corpora marked `public = true` can write to the committed `eval/` and `results/` folders.

## Layout

| Path | What's there |
|---|---|
| `config.toml` | All settings. Relative paths resolve against this file. |
| `corpus/` | Book lists for downloadable corpora (ids only, no book files). |
| `src/bookrag/` | The system: ingestion, chunking, indexing, retrieval, answering, evaluation. |
| `concepts/`, `learn/` | Concept explanations and from-scratch implementations. |
| `NOTES.md` | Log of what was tried and what changed the metrics. |
| `data/` | Gitignored: books, parsed text, indexes, caches. |
