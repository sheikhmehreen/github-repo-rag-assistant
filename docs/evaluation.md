`# Epic 7: Testing and Evaluation

## Evaluation method

`backend/tests/eval/questions.json` contains 25 questions across three public repositories: 19 answerable and 6 unanswerable. An answerable item passes only when the API cites one expected file and its answer contains one expected keyword. An unanswerable item passes when the response contains a recognized refusal phrase. This is a small lexical regression set, not a statistical or semantic quality benchmark.

Run the API locally, then run from `backend/`:

```powershell
python -m scripts.run_eval --target 0.XX
```

Replace `0.XX` with the evaluation threshold in project requirements v1.0. That threshold is not recorded in the repository or the supplied Epic 7 guide; the runner therefore requires an explicit target rather than assuming the guide's example value. Reports are written to `backend/tests/eval/results/latest.json`, which is ignored by Git.

For a resumable baseline run that checkpoints each finished question, run `python docs/baseline/run_eval_incremental.py` from the repository root. It writes to `docs/baseline/rag-eval.incremental.json` and skips question IDs already recorded there.

Live baseline (2026-12-10): **17/25** total questions passed the lexical scorer; **11/19** answerable questions passed both the expected-file and keyword checks. Of 14 completed answerable queries, **11/14** matched an expected citation (78.6%) and **13/14** matched an expected answer keyword. All **6/6** unanswerable questions were refused; there was **1** false refusal on an answerable question. Median latency was **86.733 s**, slowest was **120.019 s**, and **5** queries timed out. Per-question raw data is in `docs/baseline/rag-eval.incremental.json`; the derived summary is in `docs/baseline/rag-eval.summary.json`. The required pass threshold remains unknown until requirements v1.0 is consulted, so no acceptance target was applied.

Known limitations: matching is lexical; a semantically correct answer with different wording can fail, and a keyword in an incorrect answer can pass. Refusal phrases are a fixed list. The set is intended for regression checks, not broad model comparison.

## Ingestion benchmark

Set `BENCH_TIMINGS_FILE` in the environment of the API process to enable JSONL stage timings. Without it, the ingestion pipeline writes no timing data. `backend/scripts/count_repo_files.py` finds candidate repositories by raw Git tree size; the benchmark's `files_kept` count is the useful count after filtering. Run `backend/scripts/benchmark_ingestion.py` against a fresh storage database for each trial. Never delete project data to prepare a benchmark without first confirming the configured paths and making a backup.

The pipeline records download, processing (archive extraction and file selection), chunking, embedding, and vector insertion separately, plus kept-file and chunk counts. The benchmark runner also records API wall time. Repeated runs should use a warm-up run followed by three measured clean runs; report median stage values.

Baseline observation: a first run against `pallets/click` kept 169 files and took about 221 seconds end-to-end (218.97 seconds pipeline time). This is a single first-run observation, not a warm-up plus three measured trials and not the approximately 100-file case. The approximately 500- and 2,000-file cases were not measured. The documented defaults are 2,000 files and a 300-second ingestion timeout; these settings remain unvalidated.

## Coverage and test commands

From `backend/`, install the root `requirements-dev.txt` once, then run:

```powershell
python -m pytest -p no:randomly -q --cov=app --cov-report=term-missing
python -m pytest -q --durations=10
foreach ($seed in 1..5) { python -m pytest -q --randomly-seed=$seed; if ($LASTEXITCODE -ne 0) { break } }
```

Coverage is configured for branch measurement and an 80% minimum. Baseline run: **312 passed, 3 deselected, 92% total coverage** (Python 3.12.10, Windows; `DEBUG=false`, model cache offline). Five randomized runs also passed, each with **312 passed, 3 deselected** (seeds 1 through 5). Integration tests are excluded by default. To exercise the live ingest and query flow, start the API with working GitHub/network and LLM dependencies, set `RUN_INTEGRATION=1`, then run `python -m pytest -m integration -v`.

## Findings and decisions

- Epic 6 exposes `repo_id` on submission and `sources[].path` on query responses; the harness uses those real response fields.
- The query rate limit is 20 requests per minute. The runner defaults to a 3.1-second interval between questions.
- The URL validator intentionally requires the exact `https://github.com/owner/repo` form. The guide's suggestion to accept `www.github.com`, uppercase host spellings, or extra path segments conflicts with the established strict validator and its security tests; those inputs remain rejected.
- Pass threshold, live evaluation score, measured coverage, randomized-run outcome, and ingestion benchmark results must be filled from actual runs before declaring Epic 7 complete.
