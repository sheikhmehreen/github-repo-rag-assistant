"""Live end-to-end test against the deployed backend."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

from smoke_test import wait_for_ok

SUBMIT_PATH = "/api/repos"
STATUS_PATH = "/api/repos/{repo_id}"
QUERY_PATH = "/api/repos/{repo_id}/query"

SUBMIT_URL_FIELD = "url"
QUERY_FIELD = "question"
ID_KEYS = ("repo_id", "id")
STATUS_KEYS = ("status", "state")
ANSWER_KEYS = ("answer", "response")
SOURCES_KEYS = ("sources", "citations")
READY_VALUES = ("ready", "completed", "complete", "done", "indexed")
FAILED_VALUES = ("failed", "error")

POLL_SECONDS = 5.0

NOT_FOUND_PHRASES = (
    "not found",
    "could not find",
    "cannot find",
    "no information",
    "not mentioned",
    "does not contain",
    "not enough information",
    "do not know",
    "unable to find",
)

CASES = [
    {
        "name": "records",
        "url": "https://github.com/kennethreitz/records",
        "size": "small",
        "questions": [
            ("What is this project for?", ("sql", "database")),
            ("How do I install it?", ("pip",)),
            ("What is the maintainer favorite color?", None),
        ],
    },
    {
        "name": "flask",
        "url": "https://github.com/pallets/flask",
        "size": "medium",
        "questions": [
            (
                "How do I create a minimal Flask application?",
                ("flask(__name__)", "route"),
            ),
            ("Which template engine does Flask use?", ("jinja",)),
            ("What is the price of a commercial Flask license?", None),
        ],
    },
    {
        "name": "the-art-of-command-line",
        "url": "https://github.com/jlevy/the-art-of-command-line",
        "size": "docs-heavy",
        "questions": [
            ("What topics does this guide cover?", ("basics", "shell", "bash")),
            ("Which commands show disk usage?", ("du", "df")),
            ("Who won the 2018 football world cup?", None),
        ],
    },
]


def pick(data, keys, default=None):
    if isinstance(data, dict):
        for key in keys:
            if data.get(key) is not None:
                return data[key]
    return default


def contains_any(text: str, needles) -> bool:
    lowered = text.lower()
    return any(needle.lower() in lowered for needle in needles)


def looks_unanswered(answer: str, sources) -> bool:
    return contains_any(answer, NOT_FOUND_PHRASES) or not sources


def request_json(method: str, url: str, body=None, timeout: float = 120.0):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    request = urllib.request.Request(
        url, data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, {"raw": raw[:300]}
    except (urllib.error.URLError, OSError) as exc:
        return 0, {"error": type(exc).__name__}


def run_case(
    base: str, case: dict, ready_timeout: float, query_timeout: float
) -> dict:
    result = {
        "name": case["name"],
        "size": case["size"],
        "ready_s": None,
        "passed": 0,
        "total": len(case["questions"]),
        "notes": [],
    }
    status, data = request_json(
        "POST",
        base + SUBMIT_PATH,
        {SUBMIT_URL_FIELD: case["url"]},
        timeout=query_timeout,
    )
    repo_id = pick(data, ID_KEYS)
    if status not in (200, 201, 202) or repo_id is None:
        result["notes"].append(f"submit failed: HTTP {status}")
        return result

    started = time.monotonic()
    state = ""
    while time.monotonic() - started < ready_timeout:
        status, data = request_json(
            "GET",
            base + STATUS_PATH.format(repo_id=repo_id),
            timeout=query_timeout,
        )
        state = str(pick(data, STATUS_KEYS, "")).lower()
        if state in READY_VALUES:
            result["ready_s"] = round(time.monotonic() - started, 1)
            break
        if state in FAILED_VALUES:
            result["notes"].append(f"ingestion {state}")
            return result
        time.sleep(POLL_SECONDS)
    else:
        result["notes"].append(
            f"not ready after {ready_timeout:.0f}s (last state: {state})"
        )
        return result

    for number, (question, expected) in enumerate(case["questions"], start=1):
        began = time.monotonic()
        status, data = request_json(
            "POST",
            base + QUERY_PATH.format(repo_id=repo_id),
            {QUERY_FIELD: question},
            timeout=query_timeout,
        )
        seconds = time.monotonic() - began
        answer = str(pick(data, ANSWER_KEYS, ""))
        sources = pick(data, SOURCES_KEYS, [])
        if status != 200:
            ok = False
        elif expected is None:
            ok = looks_unanswered(answer, sources)
        else:
            ok = contains_any(answer, expected) and bool(sources)
        if ok:
            result["passed"] += 1
        else:
            result["notes"].append(
                f"Q{number} failed (HTTP {status}, {seconds:.1f}s)"
            )
    return result


def print_table(results: list[dict]) -> None:
    print("| Repo | Size | Time to ready (s) | Questions passed | Notes |")
    print("|---|---|---|---|---|")
    for result in results:
        ready = "-" if result["ready_s"] is None else result["ready_s"]
        notes = "; ".join(result["notes"]) or "ok"
        print(
            f"| {result['name']} | {result['size']} | {ready} "
            f"| {result['passed']}/{result['total']} | {notes} |"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--only", help="run only the case with this name")
    parser.add_argument("--ready-timeout", type=float, default=900.0)
    parser.add_argument("--query-timeout", type=float, default=120.0)
    parser.add_argument("--wake-timeout", type=float, default=300.0)
    args = parser.parse_args(argv)

    base = args.base_url.rstrip("/")
    cases = [case for case in CASES if args.only in (None, case["name"])]
    if not cases:
        print(f"No case named {args.only!r}", file=sys.stderr)
        return 2

    print(f"Waiting for {base}/health...")
    try:
        wait_for_ok(f"{base}/health", args.wake_timeout)
    except TimeoutError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    results = []
    for case in cases:
        print(f"Running {case['name']} ({case['size']})...", flush=True)
        results.append(
            run_case(base, case, args.ready_timeout, args.query_timeout)
        )
    print()
    print_table(results)
    all_ok = all(
        result["ready_s"] is not None
        and result["passed"] == result["total"]
        for result in results
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
