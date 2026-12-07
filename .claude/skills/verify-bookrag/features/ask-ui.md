# Question page

`scripts/ask_ui/server.py` serves a local page (http://localhost:8765 for the owner) where you ask about all books, one book or one chapter. For books it searches (by meaning or shared words), shows the 8 passages on the left and streams Gemma's cited answer, relayed through the server to Ollama. Every question and answer is appended to `data/ask_ui_log.jsonl`.

## Sub-features

- `ui-page` serves the page; `ui-books` lists the corpus's books and chapters.
- `ui-search` returns passages for `method=dense|bm25`, optionally inside one `book`; an unknown method gives HTTP 400.
- `ui-chat` relays a streamed Ollama chat, so the browser never contacts Ollama directly.
- `ui-log` appends each question, its passages and the answer to the log.
- `ui-temps` reports CPU and GPU temperature, load, power and VRAM.
- `ui-starters` serves the start screen's descriptions and example questions from `data/<corpus>/starters.json` (written by `scripts/ask_ui/make_starters.py`).

## How to get to it (user POV)

- `scripts/serve.sh` (starts Ollama if needed, then the page) and open http://localhost:8765.
- `ASK_UI_PORT` and `ASK_UI_CORPUS` choose the port and corpus; `BOOKRAG_CONFIG` the config.

## Driving it with bv

Preconditions:

- The `search` feature has run for the corpus, including `embed`.
- Ollama is up with `gemma4:12b-it-qat` and the embedding model.

- **Every endpoint plus one real answer.** `$B sh $RUN ui-probe -- "ASK_UI_CORPUS=mini $PWD/.claude/skills/verify-bookrag/bin/ui_probe.sh"`. Exit 0 and every line `ok`: page loads on port 8799, 1 book, 3 hits per method, 400 for a bad method, a streamed answer that finished, the question in the run's log, GPU in temps, and `server stopped`. Afterwards `ss -ltn | grep 8799` shows nothing.
- **In a browser.** The page itself (start screen, citations, wider-search buttons) is driven with Playwright and the installed Chrome: `uv run --python 3.12 --with playwright python <script>` with `p.chromium.launch(channel="chrome")`. Point it at the probe's port while a server runs.

## Gotchas

- The probe checks the plumbing, not answer quality. Its default question ("Who visits Scrooge first, and why?") currently gets "The passages don't say", because search by meaning ranks Staves Two and Five above Marley's visit in Stave One.
- The owner's own server uses port 8765. Never stop it, and never point a run at it; the probe refuses a port that is already in use.
- The Chrome extension's browser runs on another computer and can't reach this machine's localhost, so use Playwright for browser checks.
