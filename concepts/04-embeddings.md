# Embeddings: search by meaning

An embedding model turns a piece of text into a vector, a list of numbers (1,024 for
Qwen3-Embedding 0.6B). It is trained so that texts about the same thing get vectors pointing
in nearly the same direction, even when they share no words.

## Measuring closeness

bookrag scales every vector to length 1. Then the dot product of two vectors is the cosine
of the angle between them: close to 1 for the same direction, near 0 for unrelated text.
For the question "Who rented Netherfield?":

| Passage | Cosine similarity |
|---|---|
| "Netherfield Park is let at last, to a young man of large fortune." | 0.75 |
| "The whale rose from the sea and sank the ship." | 0.24 |

The question says "rented" and the passage says "let". The model has learnt that these are
the same event, which BM25 can't know.

## Questions and passages are treated differently

Qwen3-Embedding is trained to receive queries with a one-line instruction in front, like
`Instruct: Given a question about a book, retrieve passages that answer the question`
followed by `Query:` and the question. Passages are embedded as they are. The instruction
tells the model what kind of match to look for.

## Searching

With every chunk's vector stored as one row of a matrix, a search is a single matrix
product: 17,355 rows × 1,024 numbers times the question's vector, then the k largest
results. At this size that takes milliseconds, so bookrag needs no approximate
nearest-neighbour index. (Those matter at millions of vectors.) The 17,355 vectors take
69 MB.

Measured on an RTX 4070 (one run): embedding all chunks took 255 seconds, 68 chunks a
second. A search takes 15 to 30 ms, almost all of it spent embedding the question.

## Where each method wins

On the examples from [BM25](03-bm25.md), search by meaning finds Frankenstein and
Machiavelli, and ranks the Afghanistan passage only sixth. Each method misses what the other
finds. That's the reason for M4's plan to merge both ranked lists (reciprocal rank fusion)
instead of choosing one.

In one rough comparison, Gemma wrote 258 questions, each from one passage, and each method
searched that passage's book. Search by meaning ranked the source passage in the top 8 for
213 of them, BM25 for 205. The questions were written while looking at the passage, so they
tend to reuse its words, which helps BM25. A fair comparison needs the M3 question set.

## In bookrag

`src/bookrag/dense.py` calls the model through Ollama's `/api/embed`, so no PyTorch install
is needed. `uv run bookrag embed` builds the vectors, and
`uv run bookrag search "..." --method dense` searches them.
