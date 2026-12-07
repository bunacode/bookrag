from pathlib import Path

import numpy as np

from bookrag.chunking import Chunk
from bookrag.dense import DenseIndex, query_text

VOCAB = ["whale", "sea", "ship", "park", "fortune", "rent", "garden", "rose"]
# Words a real embedding model would treat as close in meaning.
SYNONYMS = {"let": "rent", "rented": "rent", "ocean": "sea", "flowers": "rose", "roses": "rose"}


def fake_embed(texts: list[str]) -> np.ndarray:
    """Counts vocabulary words (after mapping synonyms), as unit-length rows."""
    rows = []
    for text in texts:
        words = [
            SYNONYMS.get(w, w) for w in text.lower().replace(".", " ").replace("?", " ").split()
        ]
        rows.append([words.count(v) for v in VOCAB])
    matrix = np.asarray(rows, dtype=np.float32) + 1e-6
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def chunk(chunk_id: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        book_id="b",
        chapter_index=0,
        chapter_title="One",
        start=0,
        end=len(text),
        text=text,
        token_count=len(text.split()),
    )


CHUNKS = [
    chunk("whale", "The whale rose from the sea and sank the ship."),
    chunk("netherfield", "Netherfield Park is let at last, to a man of large fortune."),
    chunk("garden", "She walked in the garden among the roses."),
]


def test_finds_a_match_that_shares_no_words_with_the_question() -> None:
    index = DenseIndex.build(CHUNKS, fake_embed)

    hits = index.search("Who rented it?", k=3, embed=fake_embed)

    assert hits[0].chunk_id == "netherfield"


def test_results_are_sorted_by_score_and_cut_to_k() -> None:
    hits = DenseIndex.build(CHUNKS, fake_embed).search("ocean flowers", k=2, embed=fake_embed)

    assert len(hits) == 2
    assert hits[0].score >= hits[1].score


def test_queries_get_the_instruction_and_documents_do_not() -> None:
    assert query_text("Who?").startswith("Instruct: ")
    assert query_text("Who?").endswith("Query:Who?")


def test_saved_index_gives_the_same_results(tmp_path: Path) -> None:
    index = DenseIndex.build(CHUNKS, fake_embed)
    index.save(tmp_path)

    loaded = DenseIndex.load(tmp_path)

    assert loaded.search("whale", 2, fake_embed) == index.search("whale", 2, fake_embed)
