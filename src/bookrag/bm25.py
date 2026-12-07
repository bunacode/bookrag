"""Keyword search over chunks with BM25 (the bm25s library).

BM25 scores a chunk by how many of the question's words it contains, weighting rare
words more and long chunks less. Words are lowercased, English stop words dropped and
the rest stemmed, so "taken" and "takes" both match "take".
"""

import json
from dataclasses import dataclass
from pathlib import Path

import bm25s
import Stemmer

from bookrag.chunking import Chunk

_STEMMER = Stemmer.Stemmer("english")


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    score: float


class BM25Index:
    def __init__(self, retriever: bm25s.BM25, chunk_ids: list[str]):
        self.retriever = retriever
        self.chunk_ids = chunk_ids

    @classmethod
    def build(cls, chunks: list[Chunk]) -> "BM25Index":
        retriever = bm25s.BM25()
        retriever.index(_tokenize([c.text for c in chunks]), show_progress=False)
        return cls(retriever, [c.chunk_id for c in chunks])

    def save(self, directory: Path) -> None:
        self.retriever.save(directory)
        (directory / "chunk_ids.json").write_text(json.dumps(self.chunk_ids))

    @classmethod
    def load(cls, directory: Path) -> "BM25Index":
        chunk_ids = json.loads((directory / "chunk_ids.json").read_text())
        return cls(bm25s.BM25.load(directory), chunk_ids)

    def search(self, query: str, k: int) -> list[Hit]:
        tokens = _tokenize([query])
        if not tokens.vocab:  # only stop words, nothing to match
            return []
        k = min(k, len(self.chunk_ids))
        rows, scores = self.retriever.retrieve(tokens, k=k, show_progress=False)
        return [
            Hit(self.chunk_ids[row], float(score))
            for row, score in zip(rows[0], scores[0], strict=True)
            if score > 0
        ]


def _tokenize(texts: list[str]) -> bm25s.tokenization.Tokenized:
    return bm25s.tokenize(texts, stopwords="en", stemmer=_STEMMER, show_progress=False)
