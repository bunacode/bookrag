"""Local web UI: ask Gemma (via Ollama) about one chapter, or about all the books at once.

    uv run python scripts/ask_ui/server.py        # then open http://localhost:8765

For one chapter the whole chapter goes into the prompt. For a whole book or all books, a
search (by meaning or by shared words) picks the best-matching chunks and only those go
in. Needs `bookrag parse`, `chunk`, `index` and `embed` to have run, and an Ollama server
on 127.0.0.1:11434. The page sends
its chat requests to this server, which streams them through to Ollama. That way the page
only talks to the address it was loaded from, which also works through port forwarding.
"""

import http.client
import json
import os
import subprocess
from datetime import datetime
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bookrag.config import load_settings
from bookrag.search import METHODS, Searcher

PORT = int(os.environ.get("ASK_UI_PORT", "8765"))
CORPUS = os.environ.get("ASK_UI_CORPUS", "gutenberg")
OLLAMA = ("127.0.0.1", 11434)
HERE = Path(__file__).parent


@cache
def data_dir() -> Path:
    return load_settings().corpus_data_dir(CORPUS)


def parsed_dir() -> Path:
    return data_dir() / "parsed"


# Every question and answer is appended here (data/ is gitignored).
LOG = data_dir().parent / "ask_ui_log.jsonl"


@cache
def searcher() -> Searcher:
    return Searcher(load_settings(), CORPUS)


def search(question: str, k: int, method: str, book_id: str | None = None) -> list[dict]:
    results = []
    for c, score in searcher().search(question, k, method, book_id):
        book = load_book(c.book_id)
        results.append(
            {
                "chunk_id": c.chunk_id,
                "score": round(score, 3 if method == "dense" else 2),
                "book": book["title"],
                "author": book["author"],
                "chapter": c.chapter_title,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "text": c.text,
            }
        )
    return results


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
            elif url.path == "/api/search":
                method = query.get("method", "dense")
                if method not in METHODS:
                    raise ValueError(method)
                self.send_json(
                    search(query["q"], int(query.get("k", 8)), method, query.get("book"))
                )
            elif url.path == "/api/starters":
                path = data_dir() / "starters.json"  # written by make_starters.py
                self.send_json(json.loads(path.read_text()) if path.exists() else {})
            elif url.path == "/api/temps":
                self.send_json(temperatures())
            else:
                self.send(404, b"not found", "text/plain")
        except (KeyError, IndexError, ValueError):
            self.send(400, b"bad book or chapter", "text/plain")

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/chat":
            self.send(404, b"not found", "text/plain")
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        log = request.pop("log", {})
        body = json.dumps(request).encode()
        try:
            ollama = http.client.HTTPConnection(*OLLAMA, timeout=600)
            ollama.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
            reply = ollama.getresponse()
        except OSError as e:
            self.send(
                502, f"can't reach Ollama at {OLLAMA[0]}:{OLLAMA[1]}: {e}".encode(), "text/plain"
            )
            return
        # Pass Ollama's stream on line by line, so the answer appears as it is generated.
        self.send_response(reply.status)
        self.send_header("Content-Type", reply.getheader("Content-Type", "application/x-ndjson"))
        self.end_headers()
        answer, last = [], {}
        while line := reply.readline():
            self.wfile.write(line)
            self.wfile.flush()
            if reply.status == 200 and line.strip():
                last = json.loads(line)
                answer.append(last.get("message", {}).get("content", ""))
        ollama.close()
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            **log,
            "answer": "".join(answer),
        }
        if last.get("done"):
            entry["seconds"] = round(last["total_duration"] / 1e9, 2)
        with LOG.open("a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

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
    print(f"questions are logged to {LOG}")
    print(f"open http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
