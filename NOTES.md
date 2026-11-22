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

## M1: Parsing the Gutenberg EPUBs (2026-11-22)

- **Downloaded all 43 books** from `gutenberg.pglaf.org` (the main site was down).
  One manifest title was too loose ("The Ethics of Aristotle" vs the EPUB's
  "The Nicomachean ethics of Aristotle"); the metadata check caught it.
- **EPUB files don't line up with chapters.** Pride and Prejudice has 61 chapters
  in 16 XHTML files. The table of contents is noisy too (516 entries, including
  illustration captions and page numbers). Chapters come from `<h1>`–`<h4>` headings
  read in spine order.
- **Gutenberg EPUBs carry printed page numbers** (`x-ebookmaker-pageno` markers), so
  citations can include real page numbers for EPUBs, not just chapters.
- **Leviathan has 687 sub-headings** (Hobbes's margin notes). As separate sections
  they would cap every chunk at ~400 tokens and skew the chunk-size experiment.
  Short sub-sections are now merged into their chapter: 687 → 232 sections.
- **Coverage check:** parsed text vs all visible text in the cleaned HTML is ≥ 95%
  for every book (median 99.8%). What's missing is mostly contents pages, indexes,
  heading text, and Relativity's equations and tables.
- Chose `zipfile` + Beautiful Soup over EbookLib, because EbookLib is AGPL.
