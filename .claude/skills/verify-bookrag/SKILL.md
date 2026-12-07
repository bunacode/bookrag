---
name: verify-bookrag
description: Drive the bookrag CLI (`download`, `parse`, `chunk`, `index`, `embed`, `search`) and the local question page's server end to end in a disposable run directory, and keep the evidence. Use it to prove a change to downloading, EPUB parsing, chunking, search, the question page or config handling works on real Gutenberg books, not just in unit tests.
---

# Verify bookrag

bookrag is a Python CLI (uv project, Python 3.12) that downloads Project Gutenberg EPUBs, parses them into `Book` JSON, chunks them, and searches the chunks by keywords (BM25) or by meaning (Qwen3-Embedding through Ollama). A small local web server (`scripts/ask_ui/server.py`) answers questions with Gemma through Ollama. The user-facing surface is the CLI commands and that page. The owner's Ollama server and page (port 8765) may be running: use them read-only and never stop them. The `learn/` folder holds the owner's tokenizer exercises, and its tests fail on purpose until they're done. Leave it alone.

Everything goes through the helper `bin/bv` in this skill. Each run gets its own directory under `/tmp` with its own `config.toml`, so a run never reads the repo's `config.toml`/`config.local.toml` and never writes to the repo's `data/`. Two runs can go side by side. Evidence goes to `<repo>/.verify-artifacts/<RUN_ID>/` (gitignored) and survives cleanup.

## Launch

From the repo root (`~/bookrag`):

```bash
uv sync --frozen                                   # install the locked deps (once per checkout)
B=.claude/skills/verify-bookrag/bin/bv
$B new                                             # prints RUN_ID=..., RUN_DIR=..., ARTIFACTS=...
RUN=<the RUN_ID it printed>
$B seed $RUN                                       # optional: copy the 43 already-downloaded EPUBs in (no network)
```

Ready means `bv doctor $RUN` exits 0. A run starts with empty data. Either `seed` it from the repo's `data/gutenberg/books/` or download into it (feature `download`). The run config defines four corpora:

| Corpus | What it is |
|---|---|
| `gutenberg` | the repo's real manifest, `corpus/gutenberg.toml` (43 books) |
| `mini` | one small book (id 46, A Christmas Carol) for a real network download |
| `wrong` | id 46 under the wrong title/author, to trigger the manifest check |
| `private` | a folder corpus at `RUN_DIR/mybooks` (seed puts one copy of Pride and Prejudice there) |

## Doctor

```bash
$B doctor $RUN        # or `$B doctor` with no run, to check only the checkout
```

It's read-only and exits non-zero on any FAIL. It checks that uv exists and `bookrag --help` starts, that the run has its own config with no `config.local.toml`, and that `data_dir` resolves inside the run. It reports the commit and the number of uncommitted paths, how many EPUBs the run and the repo hold, whether the Qwen3-Embedding tokenizer is cached (chunking needs it), and whether gutenberg.pglaf.org is reachable (only real downloads need it). Run it first, and again whenever output looks wrong.

## Drive

```bash
$B cli $RUN <label> -- <bookrag args...>      # e.g. $B cli $RUN parse-all -- parse --corpus gutenberg
$B py  $RUN <label> <file.py>                 # Python in the project env, cwd = run dir, run config active
$B sh  $RUN <label> -- '<shell command>'      # look at state, e.g. 'ls -l data/mini/books && sha256sum data/mini/books/*'
```

`cli` runs `uv run bookrag <args>` with `BOOKRAG_CONFIG=RUN_DIR/config.toml`, cwd = the run dir, and `HF_HOME=<repo>/data/hf`. Don't pass `--config`, because the env var already selects the run config. It prints the tail of stdout/stderr and exits with the command's exit code. `py` does the same for a Python file. `bin/chunk_probe.py` is the ready-made one for chunking. `HF_HUB_OFFLINE=1` is set by default, so set `HF_HUB_OFFLINE=0` in front of `bv` if the tokenizer isn't cached yet.

The feature map in `features/README.md` holds the recipes. Start there.

## Evidence

Each `cli`/`py` call writes `command.txt`, `stdout.txt`, `stderr.txt` and `exit_code.txt` to `.verify-artifacts/<RUN_ID>/<label>/`, and `bv new` writes `commit.txt`. Use a new label per step so nothing is overwritten.

Proof standards:
- Drive the real command a user runs (`bookrag download`, `parse`, `chunk`, `index`, `embed`, `search`), and the page through `bin/ui_probe.sh` or Playwright. Use `chunk_probe.py` for the chunk rules on files that `bookrag parse` wrote. Don't build a `Book` by hand.
- Record the action and the resulting state. Exit code and stdout are the action. The files in `RUN_DIR/data/<corpus>/` are the state, so list or hash them with `$B sh`, or load the JSON with `bin/book_summary.py`, and save that output as its own labelled step.
- Check side effects, not only messages. A download proof compares the file on disk (size, sha256, metadata). A parse proof loads the JSON and checks counts.
- Network: `mini` and `wrong` really download from gutenberg.pglaf.org. That's the production path, and there's no mock. If doctor says the site is unreachable, report those steps as skipped. Don't swap in `seed` and call it a download proof.
- Name the commit (`commit.txt`) and say if the tree had uncommitted changes (doctor prints it).

## Cleanup

```bash
$B cleanup $RUN       # deletes /tmp/bookrag-verify-<RUN_ID> only; .verify-artifacts/<RUN_ID>/ stays
```

No processes are left running, since every command exits. Cleanup refuses any path outside `/tmp/bookrag-verify-*`. Never delete the repo's `data/`, which holds the owner's downloaded books and HF cache. To discard old evidence on purpose, `rm -r .verify-artifacts/<RUN_ID>`.

## Helpers

- `bin/bv`: `new | doctor | seed | cli | py | sh | cleanup`, see above (`$B` with no args prints usage).
- `bin/chunk_probe.py`: chunks parsed books with the real Qwen3-Embedding tokenizer and checks that each chunk's text equals its span, stays inside its chapter, fits the budget, and that every paragraph is covered. It exits 1 on any problem. Env: `PROBE_CORPUS`, `PROBE_BOOKS=pg1342,pg2600`, `PROBE_MAX_TOKENS`, `PROBE_OVERLAP`. Run it as `PROBE_BOOKS=pg1342 $B py $RUN chunk-pp .claude/skills/verify-bookrag/bin/chunk_probe.py`.
- `bin/ui_probe.sh`: starts the page's server on port 8799 against the run, checks every endpoint and one real Gemma answer, checks the question log, and stops the server it started. It exits 1 on the first failed check. Run it as `$B sh $RUN ui-probe -- "ASK_UI_CORPUS=mini $PWD/.claude/skills/verify-bookrag/bin/ui_probe.sh"`.
- `bin/book_summary.py`: loads the Book JSON that `bookrag parse` wrote, prints title, author, chapter/paragraph/char counts, how many paragraphs have a page, the first chapter titles and the opening text, and exits 1 if any paragraph span isn't clean. Same env as the probe. Run it as `PROBE_BOOKS=pg1342 $B py $RUN parsed-pp .claude/skills/verify-bookrag/bin/book_summary.py`.
- The whole-corpus benchmark is `scripts/verify_ingest.py` in the repo, see `features/corpus-verification.md`.

Disk: the root SSD is nearly full. A seeded and parsed run uses about 90 MB. Set `BOOKRAG_VERIFY_TMP=/media/ted/data` to put runs on the HDD instead (if it's mounted).
