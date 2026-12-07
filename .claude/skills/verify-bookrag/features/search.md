# Search the chunks

Two ways to find the chunks that fit a question. `bookrag index` builds a BM25 keyword index (shared words, stemmed, stop words dropped), and `bookrag embed` turns every chunk into a Qwen3-Embedding vector through Ollama, for search by meaning. `bookrag search "question" --method bm25|dense` prints the best chunks with book, chapter, page and score.

## Sub-features

- `index-bm25` writes `data/<corpus>/index/bm25/` in a few seconds.
- `embed-dense` writes `data/<corpus>/index/dense/vectors.npy` and `chunk_ids.json`, one 1,024-number row per chunk.
- `search-bm25` and `search-dense` return the top k chunks, best first.
- `search-bad-method` rejects anything but `bm25` or `dense` with a usage error (exit 2), not a traceback.

## How to get to it (user POV)

- `uv run bookrag index`, `uv run bookrag embed`, then `uv run bookrag search "Who rented Netherfield?" --method dense -k 5`.
- Python: `Searcher(settings, corpus).search(question, k, method, book_id=None)` from `bookrag.search`.

## Driving it with bv

Preconditions:

- The `chunk` feature has run for the corpus (`mini` is quickest: 89 chunks).
- For `embed` and `--method dense`: the owner's Ollama server is up at the run config's `[ollama] url` with `qwen3-embedding:0.6b-fp16` pulled. Check with `curl -s http://127.0.0.1:11434/api/tags`.

- **BM25 index.** `$B cli $RUN mini-index -- index --corpus mini`. Exit 0, `BM25 index over 89 chunks`.
- **Embeddings.** `$B cli $RUN mini-embed -- embed --corpus mini`. Exit 0, `done in … s` and the dense folder in the run.
- **Search both ways.** `$B cli $RUN mini-search-dense -- search "Who is the first spirit to visit Scrooge?" --method dense -k 3 --corpus mini`, and the same with `--method bm25`. Exit 0, three ranked chunks from A Christmas Carol each; dense scores are cosine similarities (about 0.7–0.8), BM25 scores are around 2.
- **Bad method.** `$B cli $RUN mini-search-badmethod -- search "x" --method nope --corpus mini`. Exit 2 and `--method must be bm25 or dense`.

## Gotchas

- Embedding the whole 43-book corpus (17,355 chunks) occupies the GPU for several minutes; don't do it in a verification run.
- `embed` and dense search need Ollama. If it is down, they fail with an httpx connection error; report that as a precondition failure, not a search bug.
- Dense search embeds each question through Ollama, so the first query after the model unloads takes a few seconds.
