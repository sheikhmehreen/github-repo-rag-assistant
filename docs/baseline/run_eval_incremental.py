"""Run the curated evaluation with an atomic checkpoint after every question."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from scripts.eval_lib import (  # noqa: E402
    EvalSet,
    Question,
    Result,
    extract_answer,
    extract_citation_paths,
    load_eval_set,
    score_question,
)
from scripts.run_eval import (  # noqa: E402
    QUERY_PATH,
    QUESTION_BODY_KEY,
    ingest_and_wait,
    post_with_backoff,
)

DEFAULT_QUESTIONS = BACKEND_DIR / "tests" / "eval" / "questions.json"
DEFAULT_OUTPUT = Path(__file__).with_name("rag-eval.incremental.json")
QUERY_DELAY_S = 3.1
INGEST_TIMEOUT_S = 900


def save_checkpoint(
    path: Path,
    base_url: str,
    eval_set: EvalSet,
    results: dict[str, Result],
) -> None:
    ordered = [asdict(results[q.id]) for q in eval_set.questions if q.id in results]
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "base_url": base_url,
        "completed": len(ordered),
        "expected": len(eval_set.questions),
        "results": ordered,
    }
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temporary_path.replace(path)


def load_checkpoint(path: Path, base_url: str, eval_set: EvalSet) -> dict[str, Result]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("base_url") != base_url:
        raise ValueError(f"{path} was created for a different base URL")
    known_ids = {question.id for question in eval_set.questions}
    results = {}
    for row in payload.get("results", []):
        if row.get("id") not in known_ids:
            raise ValueError(f"Unknown question id in checkpoint: {row.get('id')}")
        result = Result(**row)
        results[result.id] = result
    return results


def run_question(
    client: httpx.Client, repo_id: str, question: Question
) -> Result:
    started = time.perf_counter()
    answer, cited, error = "", [], None
    try:
        response = post_with_backoff(
            client,
            QUERY_PATH.format(repo_id=repo_id),
            {QUESTION_BODY_KEY: question.question},
        )
        if response.status_code == 200:
            payload = response.json()
            answer = extract_answer(payload)
            cited = extract_citation_paths(payload)
        else:
            error = f"HTTP {response.status_code}: {response.text[:300]}"
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {exc}"
    return score_question(
        question, answer, cited, time.perf_counter() - started, error
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18000")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    eval_set = load_eval_set(args.questions)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    results = load_checkpoint(args.out, args.base_url, eval_set)
    save_checkpoint(args.out, args.base_url, eval_set, results)
    print(
        f"Resuming with {len(results)}/{len(eval_set.questions)} questions already saved.",
        flush=True,
    )

    with httpx.Client(
        base_url=args.base_url, timeout=httpx.Timeout(120)
    ) as client:
        for slug, url in eval_set.repos.items():
            pending = [
                question
                for question in eval_set.questions
                if question.repo == slug and question.id not in results
            ]
            if not pending:
                continue

            print(f"[{slug}] preparing repository", flush=True)
            try:
                repo_id = ingest_and_wait(client, url, INGEST_TIMEOUT_S)
            except (httpx.HTTPError, RuntimeError, TimeoutError, KeyError) as exc:
                message = f"ingestion failed: {exc}"
                for question in pending:
                    results[question.id] = score_question(
                        question, "", [], 0, message
                    )
                    save_checkpoint(args.out, args.base_url, eval_set, results)
                    print(f"[{question.id}] saved ({message})", flush=True)
                continue

            print(f"[{slug}] running {len(pending)} questions", flush=True)
            for index, question in enumerate(pending):
                result = run_question(client, repo_id, question)
                results[question.id] = result
                save_checkpoint(args.out, args.base_url, eval_set, results)
                print(
                    f"[{question.id}] saved; passed={result.passed}, "
                    f"latency={result.latency_s:.3f}s",
                    flush=True,
                )
                if index + 1 < len(pending):
                    time.sleep(QUERY_DELAY_S)

    print(f"Saved {len(results)}/{len(eval_set.questions)} results to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
