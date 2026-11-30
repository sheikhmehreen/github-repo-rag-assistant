"""Run the curated question set against an already running API."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

from scripts.eval_lib import (
    extract_answer,
    extract_citation_paths,
    load_eval_set,
    score_question,
    summarize,
    to_markdown,
)

INGEST_PATH = "/api/repos"
STATUS_PATH = "/api/repos/{repo_id}"
QUERY_PATH = "/api/repos/{repo_id}/query"
INGEST_BODY_KEY = "url"
QUESTION_BODY_KEY = "question"
ID_KEY = "repo_id"
STATUS_KEY = "status"
READY_STATES = {"ready"}
FAILED_STATES = {"failed"}
EVAL_DIR = Path(__file__).resolve().parents[1] / "tests" / "eval"


def post_with_backoff(
    client: httpx.Client, path: str, body: dict, max_retries: int = 6
) -> httpx.Response:
    response = client.post(path, json=body)
    for attempt in range(max_retries):
        if response.status_code != 429:
            break
        header = response.headers.get("retry-after", "")
        delay = float(header) if header.isdigit() else min(2**attempt, 30)
        time.sleep(delay)
        response = client.post(path, json=body)
    return response


def ingest_and_wait(client: httpx.Client, url: str, timeout_s: float) -> str:
    response = post_with_backoff(client, INGEST_PATH, {INGEST_BODY_KEY: url})
    response.raise_for_status()
    repo_id = str(response.json()[ID_KEY])
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        status_response = client.get(STATUS_PATH.format(repo_id=repo_id))
        status_response.raise_for_status()
        state = str(status_response.json().get(STATUS_KEY, "")).lower()
        if state in READY_STATES:
            return repo_id
        if state in FAILED_STATES:
            raise RuntimeError(f"ingestion ended with status {state}")
        time.sleep(1)
    raise TimeoutError(f"repo not ready after {timeout_s:.0f}s")


def ask_questions(
    client: httpx.Client, repo_id: str, questions: list, delay: float
) -> list:
    results = []
    for question in questions:
        started = time.perf_counter()
        answer, cited, error = "", [], None
        try:
            response = post_with_backoff(
                client,
                QUERY_PATH.format(repo_id=repo_id),
                {QUESTION_BODY_KEY: question.question},
            )
            if response.status_code == 200:
                answer = extract_answer(response.json())
                cited = extract_citation_paths(response.json())
            else:
                error = f"HTTP {response.status_code}: {response.text[:300]}"
        except httpx.HTTPError as exc:
            error = f"{type(exc).__name__}: {exc}"
        results.append(
            score_question(
                question, answer, cited, time.perf_counter() - started, error
            )
        )
        if delay:
            time.sleep(delay)
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the RAG evaluation set against a live API."
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--questions", type=Path, default=EVAL_DIR / "questions.json")
    parser.add_argument(
        "--out", type=Path, default=EVAL_DIR / "results" / "latest.json"
    )
    parser.add_argument(
        "--target",
        type=float,
        required=True,
        help="required pass rate from project requirements, 0 to 1",
    )
    parser.add_argument("--ingest-timeout", type=float, default=900)
    parser.add_argument(
        "--delay",
        type=float,
        default=3.1,
        help="seconds between queries; default respects 20/minute rate limit",
    )
    parser.add_argument("--only", nargs="*", default=[])
    args = parser.parse_args(argv)
    if not 0 <= args.target <= 1:
        parser.error("--target must be between 0 and 1")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    eval_set = load_eval_set(args.questions)
    results = []
    with httpx.Client(base_url=args.base_url, timeout=httpx.Timeout(120)) as client:
        for slug, url in eval_set.repos.items():
            if args.only and slug not in args.only:
                continue
            questions = [
                question for question in eval_set.questions if question.repo == slug
            ]
            print(f"[{slug}] preparing repository")
            try:
                repo_id = ingest_and_wait(client, url, args.ingest_timeout)
            except (httpx.HTTPError, RuntimeError, TimeoutError, KeyError) as exc:
                message = f"ingestion failed: {exc}"
                results.extend(
                    score_question(question, "", [], 0, message)
                    for question in questions
                )
                print(f"[{slug}] {message}")
                continue
            print(f"[{slug}] running {len(questions)} questions")
            results.extend(ask_questions(client, repo_id, questions, args.delay))
    summary = summarize(results, args.target)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "base_url": args.base_url,
                "summary": summary,
                "results": [asdict(result) for result in results],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(to_markdown(summary, results))
    print(f"Full report: {args.out}")
    return 0 if summary["meets_target"] else 1


if __name__ == "__main__":
    sys.exit(main())
