# Private book folder

A user can point bookrag at a folder of their own EPUBs (configured in `config.local.toml` as `[corpora.<name>] source_dir = "..."`) and parse it with `--corpus <name>`. Everything generated goes under `data/<name>/`, apart from the public Gutenberg data, and the folder can't be "downloaded".

## Sub-features

- `private-parse` parses every EPUB in the folder, using the file name (without `.epub`) as the book id.
- `private-isolated` writes only under `data/private/` and leaves `data/gutenberg/` untouched.
- `private-no-download` refuses `download` for a folder corpus (covered in `download.md`, step "Folder corpus refused").

## How to get to it (user POV)

- Add `[corpora.private] source_dir = "~/books"` to `config.local.toml`, then `uv run bookrag parse --corpus private`.

## Driving it with bv

Preconditions:

- `$B seed $RUN` has run, which puts `my-pride-and-prejudice.epub` in `RUN_DIR/mybooks/`. The run config already defines `[corpora.private] source_dir = "mybooks"`, standing in for the user's `config.local.toml`.

- **Parse the folder.** Run `$B cli $RUN private-parse -- parse --corpus private`. Exit 0, stdout `1 books -> /tmp/bookrag-verify-<RUN_ID>/data/private/parsed` and `my-pride-and-prejudice    63 chapters    2079 paragraphs    709,336 chars  Pride and Prejudice`.
- **Content.** Run `PROBE_CORPUS=private $B py $RUN private-content .claude/skills/verify-bookrag/bin/book_summary.py`. Exit 0 with one entry, `my-pride-and-prejudice.json`, `chapters=63`, `dirty_spans=0`.
- **Isolation.** Run `$B sh $RUN private-before -- "find data -name '*.json' | sort"` before the parse step and `$B sh $RUN private-after -- "find data -name '*.json' | sort"` after it. The only new line is `data/private/parsed/my-pride-and-prejudice.json`.

## Gotchas

- The real user path reads `config.local.toml` next to the repo's `config.toml`. The run config replaces that merge, so this journey doesn't prove the merge itself. `tests/test_config.py::test_local_config_adds_private_corpus` covers that. Say so in the report.
- Book ids come from file names. Two files with the same stem in different corpora don't collide, because each corpus has its own folder.
- Never copy the user's real private books into a run or into `.verify-artifacts/`. Use the seeded Gutenberg copy.
