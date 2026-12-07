# bookrag verification map

This folder is the maintained source for verifying what a bookrag user can do today: download the Gutenberg corpus, parse EPUBs into books, use a private folder of books, chunk them, search the chunks by keywords or by meaning, and ask questions on the local page. Read this index, then use the matching feature file as the recipe. The eval set (M3) doesn't exist yet. Add a file here when it does.

## Baseline preconditions

- Repo at `~/bookrag`, `uv sync --frozen` done.
- `B=.claude/skills/verify-bookrag/bin/bv`, `$B new` run, and `RUN` set to the printed RUN_ID.
- `$B doctor $RUN` exits 0. Note its commit and uncommitted-path count in your report.
- Only drive runs this session created with `$B new`. Never point the CLI at the repo's own `config.toml` or `data/`, which hold the owner's books and cache.

## Driving conventions

- Every user action goes through `$B cli $RUN <label> -- <bookrag args>`, and every Python check through `$B py $RUN <label> <file>`. Use one new label per step.
- Commands are literal. Corpus names (`gutenberg`, `mini`, `wrong`, `private`) come from the run's `config.toml`, which `bv new` writes.
- `$B seed $RUN` is the offline shortcut to having books on disk. It doesn't exercise downloading.
- Run `chunk_probe.py` on the 43-book corpus with `PROBE_BOOKS` unless you mean to wait about a minute per budget.

## Proof and skip reporting

- CLI proof is `command.txt`, `stdout.txt`, `stderr.txt` and `exit_code.txt` in `.verify-artifacts/<RUN_ID>/<label>/`.
- State proof is a second, read-only step that looks at what the command wrote (`ls`/`sha256sum` saved via `$B cli`/`$B py`, `book_summary.py`, `chunk_probe.py`).
- Record the feature ID with each label (for example `download-fresh`, `parse-all`).
- If gutenberg.pglaf.org is unreachable, report the network steps as skipped with doctor's output. Don't report a seeded run as a verified download.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph on the user-visible behaviour, then exactly four H2 sections: `Sub-features`, `How to get to it (user POV)`, `Driving it with bv` (opening with `Preconditions:` and labelled steps that pair the user action, the exact command and the observable result), and `Gotchas`.

## Features

- [Download the corpus](./download.md): real download, cached rerun, manifest mismatch, refused and unknown corpora.
- [Parse books](./parse.md): EPUB to Book JSON for a whole corpus, the per-book report line, and the no-EPUB error.
- [Private book folder](./private-corpus.md): parse a folder of your own EPUBs into a separate data area.
- [Chunk parsed books](./chunking.md): `bookrag chunk`, and the chunk rules checked on real books.
- [Search the chunks](./search.md): `bookrag index`, `bookrag embed` and `bookrag search` with BM25 or by meaning.
- [Question page](./ask-ui.md): the local page's server, every endpoint and one real answer from Gemma.
- [Whole-corpus verification](./corpus-verification.md): `scripts/verify_ingest.py`, the benchmark behind the walkthrough page.
