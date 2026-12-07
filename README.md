# bookrag

Question answering over a local library of books, built as a measured engineering
project rather than a demo. Every retrieval and answering choice is compared against
a baseline on a fixed evaluation set, and one command reproduces all the numbers.

The project is also a way to learn the ideas underneath it (tokens, BM25, embeddings,
attention, reranking, ...). `learn/` holds step-by-step lessons that rebuild them from
scratch, starting with a BPE tokenizer; that is the only one so far, and lessons 2 to 4
are still in progress.

> Status: M1 (ingestion) is done and M2 is under way. Books are downloaded, parsed and
> chunked; every chunk can be found by keyword search (BM25) or by meaning (Qwen3-Embedding);
> and a local web page answers questions with Gemma 4 12B, citing book, chapter and page.
> The eval harness (M3) comes next, and results tables will appear here once it lands.

## Quick start

```bash
uv sync                      # install pinned dependencies (Python 3.12 is fetched if needed)
uv run bookrag download      # fetch the public-domain Gutenberg corpus into data/
uv run pytest                # run the tests
```

## Asking the books questions

The question page runs entirely on your machine. It needs [Ollama](https://ollama.com) for
two models: Gemma 4 12B, which writes the answers, and Qwen3-Embedding 0.6B, which turns
text into vectors for search by meaning. On an RTX 4070 (12 GB) both fit on the GPU
together, using about 9.5 GB.

**1. Install Ollama and the two models.** The official installer needs sudo:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull gemma4:12b-it-qat            # 7.2 GB, writes the answers
ollama pull qwen3-embedding:0.6b-fp16    # 1.2 GB, search by meaning
```

Without sudo, unpack the release into any folder and keep the models next to it:

```bash
mkdir -p ~/ollama && cd ~/ollama
curl -fL -o ollama.tar.zst https://ollama.com/download/ollama-linux-amd64.tar.zst
tar --use-compress-program=zstd -xf ollama.tar.zst && rm ollama.tar.zst
export OLLAMA_MODELS=~/ollama/models PATH=~/ollama/bin:$PATH
ollama serve &                           # then the two `ollama pull` lines above
```

The model names and the server address are in `config.toml` under `[ollama]`.

**2. Build the search data** (once, or again after changing the parser or chunker):

```bash
uv run bookrag parse    # EPUB -> clean text with chapters and pages      (about 4 s)
uv run bookrag chunk    # text -> 17,355 chunks of at most 512 tokens      (about 55 s)
uv run bookrag index    # keyword index (BM25)                             (about 3 s)
uv run bookrag embed    # one vector per chunk, needs Ollama running       (about 4 min on an RTX 4070)
uv run python scripts/ask_ui/make_starters.py   # example questions for the start page (optional)
```

**3. Start the page:**

```bash
scripts/serve.sh        # starts Ollama if it isn't running, then the page
```

and open http://localhost:8765. If you set `OLLAMA_MODELS` in step 1, set it here too.

You can ask about all the books, one book, or one chapter. For all books or one book, a
search picks the 8 passages that fit the question best, either by meaning or by shared
words (the menu at the top), and Gemma answers from those alone, citing each one; click a
citation to see the passage. For one chapter, the whole chapter goes into the prompt. When
the answer isn't in what Gemma was given, it says so and offers to search wider. The page
also shows CPU and GPU temperatures, and every question and answer is saved to
`data/ask_ui_log.jsonl`.

To see what the search finds without the model, use `uv run bookrag search "your question"`
with `--method dense` (meaning) or `--method bm25` (shared words).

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
| `learn/` | Lessons (Jupyter notebooks) that rebuild the ideas from scratch, with tests. |
| `NOTES.md` | Log of what was tried and what changed the metrics. |
| `data/` | Gitignored: books, parsed text, indexes, caches. |
