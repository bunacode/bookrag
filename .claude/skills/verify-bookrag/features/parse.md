# Parse books

`bookrag parse` turns every EPUB of a corpus into one Book JSON file, with chapters found from headings, Gutenberg's licence text removed, and paragraphs stored as character ranges into one clean text. It prints one line per book with its chapter, paragraph and character counts.

## Sub-features

- `parse-all` parses every `*.epub` in the corpus's book folder into `data/<corpus>/parsed/<id>.json`.
- `parse-report` prints `<id> <n> chapters <n> paragraphs <n> chars <title>` per book.
- `parse-content` writes books whose chapters, text and spans are right (checked with `book_summary.py`).
- `parse-no-epubs` fails with a usage error when the book folder has no EPUBs.

## How to get to it (user POV)

- `uv run bookrag parse` (default corpus `gutenberg`).
- `uv run bookrag parse --corpus <name>`.

## Driving it with bv

Preconditions:

- `$B seed $RUN` has run (43 EPUBs in `RUN_DIR/data/gutenberg/books/`), or the `download` feature has filled a corpus.

- **Parse the corpus.** Run `$B cli $RUN parse-all -- parse --corpus gutenberg`. Exit 0, stdout starts `43 books -> /tmp/bookrag-verify-<RUN_ID>/data/gutenberg/parsed` and has 43 book lines, including `pg1342    63 chapters    2079 paragraphs    709,336 chars  Pride and Prejudice` (counts at commit 5fd69f9).
- **Files written.** Run `PROBE_BOOKS=pg1342,pg2600,pg3207 $B py $RUN parse-content .claude/skills/verify-bookrag/bin/book_summary.py`. Exit 0, and each book shows `dirty_spans=0`. Pride and Prejudice shows `chapters=63`, `paragraphs_with_page=2059`, first chapters `['Front matter', 'PREFACE.', 'Chapter I.', 'CHAPTER II.']`.
- **Every book loads.** Run `$B py $RUN parse-content-all .claude/skills/verify-bookrag/bin/book_summary.py`. Exit 0 with 43 entries.
- **No EPUBs.** Empty a corpus folder and parse it. Run `$B cli $RUN parse-no-epubs -- parse --corpus wrong` on a run where `data/wrong/books/` is empty or missing. Exit 2 and stderr `Invalid value: no .epub files in …`.

## Gotchas

- `parse` doesn't check the manifest. After the download mismatch journey, `parse --corpus wrong` happily parses A Christmas Carol.
- Only Pride and Prejudice gets printed page numbers. On Liberty uses `[Pg 27]` markers that `_page_number` rejects (a known bug as of 2026-12-07), so `paragraphs_with_page=0` there is current behaviour, not a run failure. Update this line when the bug is fixed.
- On Liberty's chapter titles all start with the book's title heading (`On Liberty. By John Stuart Mill. › II.`), because the title-heading skip only fires when the heading is contained in the book title. Known quirk.
- Pride and Prejudice's `Front matter` begins with a contents list (`PREFACE. List of Illustrations. Chapter: I., II., …`) that isn't under a Contents heading, so it isn't skipped.
- Parsing all 43 books takes about 4 s. Output is overwritten on each run, so use a fresh run to prove a change.
