"""Drive API ingestions and format opt-in pipeline timing records."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx

from scripts.run_eval import (
    FAILED_STATES,
    ID_KEY,
    INGEST_BODY_KEY,
    INGEST_PATH,
    READY_STATES,
    STATUS_KEY,
    STATUS_PATH,
    post_with_backoff,
)

STAGES = ("download", "processing", "chunking", "embedding", "insertion")
HEADER = "| Repo | Status | Files kept | Chunks | Download s | Processing s | Chunking s | Embedding s | Insertion s | Pipeline total s | API wall s |"


def slug_from_url(url: str) -> str:
    return "/".join(url.rstrip("/").removesuffix(".git").split("/")[-2:])


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def run_one(client: httpx.Client, url: str, timings_file: Path, timeout: float) -> dict:
    slug = slug_from_url(url)
    offset = len(read_lines(timings_file))
    started = time.perf_counter()
    response = post_with_backoff(client, INGEST_PATH, {INGEST_BODY_KEY: url})
    response.raise_for_status()
    repo_id = str(response.json()[ID_KEY])
    deadline = time.monotonic() + timeout
    status = "timeout"
    while time.monotonic() < deadline:
        response = client.get(STATUS_PATH.format(repo_id=repo_id))
        response.raise_for_status()
        state = str(response.json().get(STATUS_KEY, "")).lower()
        if state in READY_STATES | FAILED_STATES:
            status = state
            break
        time.sleep(0.5)
    wall = time.perf_counter() - started
    record = None
    for _ in range(20):
        for line in read_lines(timings_file)[offset:]:
            row = json.loads(line)
            if row["label"].lower() == slug.lower():
                record = row
                break
        if record:
            break
        time.sleep(0.25)
    return {"slug": slug, "status": status, "wall": wall, "record": record}


def format_row(result: dict) -> str:
    record = result["record"]
    if not record:
        return f"| {result['slug']} | {result['status']} | - | - | - | - | - | - | - | - | {result['wall']:.1f} | timing unavailable (possibly a duplicate repo) |"
    stages = record["stages"]
    values = " | ".join(f"{stages.get(key, 0):.1f}" for key in STAGES)
    counts = record["counts"]
    return f"| {result['slug']} | {result['status']} | {counts.get('files_kept', '-')} | {counts.get('chunks', '-')} | {values} | {record['total_s']:.1f} | {result['wall']:.1f} |"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark repository ingestion.")
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--timings-file", type=Path, default=Path("bench_timings.jsonl")
    )
    parser.add_argument("--timeout", type=float, default=1800)
    args = parser.parse_args(argv)
    rows = []
    with httpx.Client(base_url=args.base_url, timeout=httpx.Timeout(60)) as client:
        for url in args.urls:
            print(f"ingesting {url} ...", flush=True)
            try:
                rows.append(
                    format_row(run_one(client, url, args.timings_file, args.timeout))
                )
            except httpx.HTTPError as exc:
                rows.append(
                    format_row(
                        {
                            "slug": slug_from_url(url),
                            "status": f"error: {exc}",
                            "wall": 0,
                            "record": None,
                        }
                    )
                )
    print(HEADER)
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
