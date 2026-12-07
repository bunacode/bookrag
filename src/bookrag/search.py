"""One entry point for finding chunks: by shared words (BM25) or by meaning (dense)."""

from pathlib import Path

from bookrag.bm25 import BM25Index, Hit
from bookrag.chunking import Chunk, load_chunks
from bookrag.config import Settings
from bookrag.dense import DenseIndex, OllamaEmbedder

METHODS = ("dense", "bm25")


class Searcher:
    """Loads a corpus's chunks and both indexes once, then answers searches."""

    def __init__(self, settings: Settings, corpus: str = "gutenberg"):
        data_dir = settings.corpus_data_dir(corpus)
        paths = sorted((data_dir / "chunks").glob("*.jsonl"))
        self.chunks: dict[str, Chunk] = {c.chunk_id: c for p in paths for c in load_chunks(p)}
        self.bm25 = BM25Index.load(data_dir / "index" / "bm25")
        dense_dir: Path = data_dir / "index" / "dense"
        self.dense = DenseIndex.load(dense_dir) if dense_dir.exists() else None
        self.embedder = OllamaEmbedder(settings.ollama.url, settings.ollama.embedding_model)

    def search(
        self, question: str, k: int, method: str = "dense", book_id: str | None = None
    ) -> list[tuple[Chunk, float]]:
        """The k best chunks, best first. With book_id, only that book's chunks count.

        Inside one book every chunk is ranked first (a few ms) and then filtered, so the
        result is exact rather than whatever of the book happens to be in a global top k.
        """
        pool = len(self.chunks) if book_id else k
        hits = self._hits(question, pool, method)
        if book_id:
            hits = [h for h in hits if self.chunks[h.chunk_id].book_id == book_id]
        return [(self.chunks[h.chunk_id], h.score) for h in hits[:k]]

    def _hits(self, question: str, k: int, method: str) -> list[Hit]:
        if method == "bm25":
            return self.bm25.search(question, k)
        if method == "dense":
            if self.dense is None:
                raise RuntimeError("no dense index yet; run `bookrag embed`")
            return self.dense.search(question, k, self.embedder)
        raise ValueError(f"unknown search method {method!r}; use one of {METHODS}")
