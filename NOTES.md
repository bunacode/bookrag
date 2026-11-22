# Notes

What we tried, what moved the metrics, and what didn't. Newest entries at the bottom.

## M0: Setup (2026-11-22)

**Stack decisions** (see the reasoning in the README once it's written up):

- BM25 (`bm25s`), dense search (Qwen3-Embedding-0.6B in LanceDB) and fusion (RRF) are
  kept as separate components we own, so each can be switched off for ablations.
- Reranker: Qwen3-Reranker-0.6B, with bge-reranker-v2-m3 and the 4B as comparisons.
- Local LLM: Gemma 4 12B (QAT, Q4) via Ollama; Qwen3 8B/14B as comparisons.
- Big model (offline only): Claude, for building the eval set and for contextual
  enrichment. All outputs cached on disk; cost logged.

**Eval design decisions made up front:**

- Gold relevance is a *character span* in the source book, not a chunk id. Chunk ids
  change with chunk size; spans don't, so results stay comparable across chunk sizes.
- Generated questions tend to reuse the passage's wording, which favours BM25. The
  question prompt asks for paraphrases, and results are reported per question type.

**Corpus:** 43 Project Gutenberg books in clusters (Austen, Dickens, Holmes, Brontës,
Wells, Verne, Darwin and science, philosophy, political philosophy). Each downloaded
EPUB is checked against the manifest's title and author.

**Hiccup:** Project Gutenberg was down for maintenance on the first download attempt
(HTTP 503). The downloader keeps finished books and can be re-run.
