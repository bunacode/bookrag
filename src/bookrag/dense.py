"""Search by meaning: Qwen3-Embedding vectors for every chunk, compared by cosine similarity.

Each chunk becomes a vector of 1,024 numbers, computed by the embedding model running in
Ollama. A question is embedded the same way, with a short instruction in front, as the
Qwen3-Embedding model card recommends for queries. The chunks whose vectors point in the
most similar direction (highest cosine similarity) are the best matches. With 17k chunks
a plain matrix product over all of them takes milliseconds, so there is no approximate
index yet.
"""

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np

from bookrag.bm25 import Hit
from bookrag.chunking import Chunk

QUERY_INSTRUCTION = "Given a question about a book, retrieve passages that answer the question"

# Texts in, one unit-length row per text out.
Embedder = Callable[[list[str]], np.ndarray]


class OllamaEmbedder:
    def __init__(self, url: str, model: str, batch_size: int = 32):
        self.client = httpx.Client(base_url=url, timeout=600)
        self.model = model
        self.batch_size = batch_size

    def __call__(self, texts: list[str]) -> np.ndarray:
        rows = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            # Chunks are at most 512 tokens. truncate=False makes Ollama fail rather than
            # silently cut a longer text.
            response = self.client.post(
                "/api/embed",
                json={
                    "model": self.model,
                    "input": batch,
                    "truncate": False,
                    "options": {"num_ctx": 1024},
                },
            )
            response.raise_for_status()
            rows.extend(response.json()["embeddings"])
        return _unit_rows(np.asarray(rows, dtype=np.float32))


def query_text(question: str) -> str:
    return f"Instruct: {QUERY_INSTRUCTION}\nQuery:{question}"


class DenseIndex:
    def __init__(self, vectors: np.ndarray, chunk_ids: list[str]):
        self.vectors = vectors
        self.chunk_ids = chunk_ids

    @classmethod
    def build(cls, chunks: list[Chunk], embed: Embedder) -> "DenseIndex":
        return cls(embed([c.text for c in chunks]), [c.chunk_id for c in chunks])

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / "vectors.npy", self.vectors)
        (directory / "chunk_ids.json").write_text(json.dumps(self.chunk_ids))

    @classmethod
    def load(cls, directory: Path) -> "DenseIndex":
        chunk_ids = json.loads((directory / "chunk_ids.json").read_text())
        return cls(np.load(directory / "vectors.npy"), chunk_ids)

    def search(self, question: str, k: int, embed: Embedder) -> list[Hit]:
        query = embed([query_text(question)])[0]
        scores = self.vectors @ query  # rows are unit length, so this is cosine similarity
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [Hit(self.chunk_ids[i], float(scores[i])) for i in top]


def _unit_rows(matrix: np.ndarray) -> np.ndarray:
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
