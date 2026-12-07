from pathlib import Path

from bookrag.bm25 import BM25Index
from bookrag.chunking import Chunk, load_chunks, save_chunks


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
    chunk("whale", "The white whale rose from the sea and sank the ship."),
    chunk("netherfield", "Netherfield Park is let at last, to a young man of large fortune."),
    chunk("garden", "She walked in the garden among the roses every morning."),
]


def test_finds_the_chunk_that_shares_the_words() -> None:
    hits = BM25Index.build(CHUNKS).search("Who has taken Netherfield Park?", k=3)

    assert hits[0].chunk_id == "netherfield"


def test_stemming_matches_other_forms_of_a_word() -> None:
    hits = BM25Index.build(CHUNKS).search("walking", k=1)

    assert [h.chunk_id for h in hits] == ["garden"]


def test_no_hits_for_stop_words_or_unknown_words() -> None:
    index = BM25Index.build(CHUNKS)

    assert index.search("the and of", k=3) == []
    assert index.search("xyzzy", k=3) == []


def test_saved_index_gives_the_same_results(tmp_path: Path) -> None:
    index = BM25Index.build(CHUNKS)
    index.save(tmp_path)

    assert BM25Index.load(tmp_path).search("white whale", k=2) == index.search("white whale", k=2)


def test_chunks_round_trip_through_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "chunks" / "b.jsonl"
    save_chunks(path, CHUNKS)

    assert load_chunks(path) == CHUNKS
