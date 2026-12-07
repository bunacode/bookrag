# Download the corpus

`bookrag download` fetches every book in a corpus manifest from Project Gutenberg's mirror, skips books already on disk, and checks each EPUB's own title and author against the manifest. A wrong id fails the command instead of leaving the wrong book in place unnoticed.

## Sub-features

- `download-fresh` downloads a book that isn't on disk and reports it as `downloaded`.
- `download-cached` reruns without network traffic for books already present and reports `cached`.
- `download-mismatch` reports `MISMATCH` with the expected and actual title/author and exits 1.
- `download-folder-refused` refuses a folder corpus with a usage error (exit 2).
- `download-unknown-corpus` fails on a corpus name that isn't configured (exit 1).

## How to get to it (user POV)

- `uv run bookrag download` (default corpus `gutenberg`).
- `uv run bookrag download --corpus <name>` for another configured corpus.

## Driving it with bv

Preconditions:

- `$B doctor $RUN` exits 0 and reports gutenberg.pglaf.org reachable.
- `RUN_DIR/data/mini/` and `RUN_DIR/data/wrong/` don't exist yet (fresh run).

- **Fresh download.** Download the one-book corpus. Run `$B cli $RUN download-fresh -- download --corpus mini`. Exit 0, stdout has `[ok      ]     46  A Christmas Carol  (downloaded)` and `All 1 books downloaded and verified.`
- **File on disk.** Look at what was written. Run `$B sh $RUN download-fresh-file -- 'ls -l data/mini/books/ && sha256sum data/mini/books/pg46.epub ~/bookrag/data/gutenberg/books/pg46.epub'`. One file `pg46.epub` of about 148 KB and no `.part` file. On 2026-12-07 its sha256 was `86b33cf1…6b730f75`, identical to the owner's copy.
- **Cached rerun.** Run the same command again. Run `$B cli $RUN download-cached -- download --corpus mini`. Exit 0 and the line ends `(cached)`. It returns immediately, without the 2 s politeness delay.
- **Mismatch.** Download id 46 under the wrong title. Run `$B cli $RUN download-mismatch -- download --corpus wrong`. Exit 1, stdout `[MISMATCH]     46  Pride and Prejudice  (downloaded)`, and stderr names `title: expected 'Pride and Prejudice', EPUB says 'A Christmas Carol in Prose; …'`, the author mismatch and `1 book(s) did not match the manifest; fix their ids.`
- **Folder corpus refused.** Run `$B cli $RUN download-folder-refused -- download --corpus private`. Exit 2 and stderr `Invalid value: corpus 'private' reads a local folder; nothing to download`.
- **Unknown corpus.** Run `$B cli $RUN download-unknown -- download --corpus nosuch`. Exit 1, and stderr ends with the KeyError `unknown corpus 'nosuch' (configured corpora: gutenberg, mini, private, wrong)`. The terminal formatter wraps it over two lines, so search for `unknown corpus 'nosuch'`.

## Gotchas

- The mismatched EPUB stays on disk in `data/wrong/books/`. A rerun reports it `(cached)` and still `MISMATCH`. Delete it from the run dir to repeat the fresh-mismatch step.
- An unknown corpus currently prints a full Python traceback before the KeyError line (seen 2026-12-07). The exit code and the message are right, so assert on those.
- A full `--corpus gutenberg` download of 43 books takes a few minutes because of the 2 s delay. Use `mini` to prove downloading and `$B seed` to get the full corpus.
- Gutenberg's main site has been down before (HTTP 503). The CLI then prints `Download failed: …` and exits 1, keeping finished books. Report that as an outside failure with the stderr.
