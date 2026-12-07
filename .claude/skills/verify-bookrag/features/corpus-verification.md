# Whole-corpus verification

`scripts/verify_ingest.py` is the repo's own benchmark over all 43 books. It reruns the manifest check offline, times parsing, checks every span rule, measures how much visible text the parser keeps, and chunks the corpus with the real tokenizer at 256, 512 and 1024 tokens and at 512 with overlap. It writes `results/ingest_verification.json`, which is committed and feeds the walkthrough page.

## Sub-features

- `corpus-metadata` gives 43 of 43 books matching the manifest.
- `corpus-spans` gives zero span violations across all paragraphs.
- `corpus-coverage` keeps at least 94% of visible text in every book.
- `corpus-chunks` gives zero chunks over budget and zero chunk-rule violations at every budget.

## How to get to it (user POV)

- `HF_HOME=data/hf uv run python scripts/verify_ingest.py` from the repo root, after `bookrag download`.

## Driving it with bv

Preconditions:

- `$B seed $RUN` has run. The script reads books through the run config, so the repo's books are only copied, never touched.
- About 5 minutes and a free core.

- **Run it in the run dir.** Run `$B py $RUN corpus-verify ~/bookrag/scripts/verify_ingest.py`. Exit 0. The result file lands in `RUN_DIR/results/ingest_verification.json`, which leaves the committed one alone. Save it as evidence before cleanup with `$B sh $RUN corpus-verify-result -- 'cat results/ingest_verification.json'`.
- **Read the result.** Check `metadata.mismatches` is `{}`, `parse.span_violations` is `[]`, `coverage.min` ≥ 0.94, and for every entry in `chunking`, `over_budget` is 0 and `violations` is `[]`. At commit 5fd69f9 these were `{}`, `[]`, 0.945, and 0/[] for all four configs.
- **Compare with the committed numbers.** Run `$B sh $RUN corpus-verify-diff -- 'diff <(jq -S "del(.. | .seconds?, .total_s_per_run?, .encode_batch_s?, .parse_s_median?, .parse_s_min?, .parse_s_max?)" results/ingest_verification.json) <(jq -S "del(.. | .seconds?, .total_s_per_run?, .encode_batch_s?, .parse_s_median?, .parse_s_min?, .parse_s_max?)" ~/bookrag/results/ingest_verification.json)'`. Timings differ by about 1%, and counts should be identical unless the code changed.

## Gotchas

- Running the script from the repo root overwrites the committed `results/ingest_verification.json`. Only run it there when you mean to update the published numbers, and then rebuild the walkthrough page (`.handoff/walkthrough-builder/build.py`, kept out of git).
- The script's Python helpers `_clean`, `_parse_xhtml` and `_page_number` are private parser functions. If they're renamed, the script breaks before any check runs.
- Timings are machine-specific (i7-12700F for the committed numbers). Compare counts and invariants, not seconds.
