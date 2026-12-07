"""Local web UI: ask Gemma (via Ollama) a question about one chapter of a parsed book.

    uv run python scripts/chapter_chat/server.py        # then open http://localhost:8765

Needs `bookrag parse` to have run and an Ollama server on 127.0.0.1:11434. The page talks
to Ollama directly (Ollama allows requests from http://localhost:*); this server only
serves the page, the parsed books and the machine's temperatures.
"""

import json
import subprocess
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bookrag.config import load_settings

PORT = 8765
HERE = Path(__file__).parent


@cache
def parsed_dir() -> Path:
    return load_settings().corpus_data_dir("gutenberg") / "parsed"


@cache
def load_book(book_id: str) -> dict:
    path = parsed_dir() / f"{book_id}.json"
    if path.parent != parsed_dir() or not path.exists():
        raise KeyError(book_id)
    return json.loads(path.read_text())


def list_books() -> list[dict]:
    books = []
    for path in sorted(parsed_dir().glob("*.json")):
        book = load_book(path.stem)
        books.append(
            {
                "id": book["book_id"],
                "title": book["title"],
                "author": book["author"],
                "chapters": [
                    {"index": c["index"], "title": c["title"], "chars": c["end"] - c["start"]}
                    for c in book["chapters"]
                ],
            }
        )
    return sorted(books, key=lambda b: (b["author"], b["title"]))


def chapter(book_id: str, index: int) -> dict:
    book = load_book(book_id)
    ch = book["chapters"][index]
    text = book["text"]
    return {
        "book": book["title"],
        "author": book["author"],
        "title": ch["title"],
        "paragraphs": [
            {"text": text[p["start"] : p["end"]], "page": p["page"]} for p in ch["paragraphs"]
        ],
    }


def temperatures() -> dict:
    """CPU from the coretemp driver, GPU from nvidia-smi. Missing sensors are left out."""
    out = {}
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        if (hw / "name").read_text().strip() == "coretemp":
            out["cpu_c"] = max(int(t.read_text()) for t in hw.glob("temp*_input")) / 1000
    try:
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu,utilization.gpu,power.draw,memory.used",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.split(",")
        out.update(
            gpu_c=float(gpu[0]),
            gpu_util=float(gpu[1]),
            gpu_w=float(gpu[2]),
            gpu_mem_mb=float(gpu[3]),
        )
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass
    return out


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/api/books":
                self.send_json(list_books())
            elif url.path == "/api/chapter":
                self.send_json(chapter(query["book"], int(query["chapter"])))
            elif url.path == "/api/temps":
                self.send_json(temperatures())
            else:
                self.send(404, b"not found", "text/plain")
        except (KeyError, IndexError, ValueError):
            self.send(400, b"bad book or chapter", "text/plain")

    def send_json(self, data) -> None:
        self.send(200, json.dumps(data).encode(), "application/json")

    def send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


if __name__ == "__main__":
    print(f"{len(list(parsed_dir().glob('*.json')))} parsed books in {parsed_dir()}")
    print(f"open http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
