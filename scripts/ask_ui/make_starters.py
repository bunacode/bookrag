"""Write the start screen's content: a one-line description and example questions per book.

    uv run python scripts/ask_ui/make_starters.py

For each book, Gemma writes a one-sentence description from what it knows of the book.
Then passages spread through the book are picked, and for each one Gemma writes a
question that a newcomer might ask and that the passage answers. A question is kept only
if a whole-book search by meaning ranks its source passage in the top 8, which is what
the page will hand to Gemma. Where each search method ranks the source passage is saved
too, so the file doubles as a small first comparison of the two methods.
"""

import json
import time

import httpx

from bookrag.config import load_settings
from bookrag.ingest.document import Book
from bookrag.search import Searcher

QUESTIONS_PER_BOOK = 3
CANDIDATES_PER_BOOK = 6  # passages tried, spread evenly through the book
TOP_K = 8  # the number of passages the page gives Gemma
MIN_TOKENS = 250  # skip short chunks; they rarely hold a question-worthy fact

DESCRIBE = (
    "In one sentence of at most 25 words, tell someone who has never heard of {title} by "
    "{author} what the book is about. Reply with the sentence only."
)
ASK = (
    "Passage from {title} by {author}:\n\n{text}\n\n"
    "Write one short question, at most 15 words, that someone who has never read this book "
    "might ask and that this passage answers. Name the people or ideas plainly. Do not "
    "mention the passage, the chapter or page numbers. Reply with the question only."
)


def main() -> None:
    settings = load_settings()
    data_dir = settings.corpus_data_dir("gutenberg")
    searcher = Searcher(settings)
    ollama = httpx.Client(base_url=settings.ollama.url, timeout=600)

    def gemma(prompt: str) -> str:
        response = ollama.post(
            "/api/chat",
            json={
                "model": settings.ollama.chat_model,
                "stream": False,
                "think": False,
                "options": {"num_ctx": 32768, "temperature": 0.3},
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        response.raise_for_status()
        return response.json()["message"]["content"].replace("*", "").strip().strip('"')

    books_out, tried = {}, []
    start = time.perf_counter()
    for path in sorted((data_dir / "parsed").glob("*.json")):
        book = Book.load(path)
        names = {"title": book.title, "author": book.author}
        chunks = [
            c
            for c in searcher.chunks.values()
            if c.book_id == book.book_id and c.chapter_index > 0 and c.token_count >= MIN_TOKENS
        ]
        chunks.sort(key=lambda c: c.start)
        step = len(chunks) / (CANDIDATES_PER_BOOK + 1)
        candidates = [chunks[int(step * (i + 1))] for i in range(CANDIDATES_PER_BOOK)]

        kept = []
        # Every candidate is tried, even after 3 have passed, so the method comparison
        # below counts all of them rather than stopping when dense has done well.
        for chunk in candidates:
            question = gemma(ASK.format(text=chunk.text, **names))
            ranks = {}
            for method in ("dense", "bm25"):
                found = searcher.search(question, TOP_K, method, book.book_id)
                ids = [c.chunk_id for c, _ in found]
                ranks[method] = ids.index(chunk.chunk_id) + 1 if chunk.chunk_id in ids else None
            record = {"question": question, "chunk_id": chunk.chunk_id, "rank": ranks}
            tried.append(record)
            if ranks["dense"] is not None and len(kept) < QUESTIONS_PER_BOOK:
                kept.append(record)

        books_out[book.book_id] = {
            "title": book.title,
            "author": book.author,
            "description": gemma(DESCRIBE.format(**names)),
            "questions": kept,
        }
        print(
            f"{book.book_id:>8}  {len(kept)} kept of {len(candidates)} tried  {book.title[:45]}",
            flush=True,
        )

    found = {m: sum(r["rank"][m] is not None for r in tried) for m in ("dense", "bm25")}
    summary = {
        "questions_tried": len(tried),
        "source_in_top_8": found,
        "seconds": round(time.perf_counter() - start),
    }
    out = data_dir / "starters.json"
    out.write_text(
        json.dumps({"summary": summary, "books": books_out}, indent=1, ensure_ascii=False)
    )
    print(json.dumps(summary, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
