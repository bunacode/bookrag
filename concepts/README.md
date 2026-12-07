# Concepts

Short notes on the ideas bookrag is built from, written for someone who knows some Python
but hasn't built a search or RAG system before. Each note explains one idea, shows where it
lives in the code, and uses examples and numbers measured on this project's 43 books.

| Note | What it covers | Code |
|---|---|---|
| [01 Tokens](01-tokens.md) | What a token is, byte-pair encoding, why chunk sizes are counted in tokens | `src/bookrag/tokens.py` |
| [02 Chunking](02-chunking.md) | Why books are cut into pieces, and how bookrag cuts them | `src/bookrag/chunking.py` |
| [03 BM25](03-bm25.md) | Ranking passages by the words they share with the question | `src/bookrag/bm25.py` |
| [04 Embeddings](04-embeddings.md) | Ranking passages by meaning with vectors | `src/bookrag/dense.py` |
| [05 Grounded answers](05-grounded-answers.md) | Getting a language model to answer only from the passages and cite them | `scripts/ask_ui/` |

More notes will follow the milestones: evaluation metrics (M3), rank fusion and rerankers (M4).
