"""Check the not-found threshold against one evaluation run.

Joins one evaluation report with the backend log saved during the same run.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

RETRIEVAL_PREFIX = "retrieval repo_id="


def parse_log_lines(lines: list[str]) -> list[dict]:
    """Return retrieval log records in order. Docker prefixes are ignored."""
    records = []
    for line in lines:
        start = line.find("{")
        if start == -1:
            continue
        try:
            record = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if str(record.get("message", "")).startswith(RETRIEVAL_PREFIX):
            records.append(record)
    return records


def build_rows(results: list[dict], records: list[dict]) -> list[dict]:
    if len(results) != len(records):
        raise ValueError(
            f"{len(results)} eval results but {len(records)} retrieval log lines. "
            "Save the backend log of ONE complete eval run (fresh start)."
        )
    return [
        {
            "id": result["id"],
            "answerable": bool(result["answerable"]),
            "refused": bool(result["refused"]),
            "passed": bool(result["passed"]),
            "top_similarity": record.get("top_similarity"),
            "rerank_top": record.get("rerank_top"),
            "rerank_s": record.get("rerank_s"),
        }
        for result, record in zip(results, records, strict=True)
    ]


def summarize(rows: list[dict], threshold: float) -> dict:
    answerable = [
        r["top_similarity"]
        for r in rows
        if r["answerable"] and r["top_similarity"] is not None
    ]
    unanswerable = [
        r["top_similarity"]
        for r in rows
        if not r["answerable"] and r["top_similarity"] is not None
    ]
    lowest_answerable = min(answerable, default=None)
    highest_unanswerable = max(unanswerable, default=None)
    gap = (
        None
        if lowest_answerable is None or highest_unanswerable is None
        else round(lowest_answerable - highest_unanswerable, 3)
    )
    rerank_times = [r["rerank_s"] for r in rows if r["rerank_s"] is not None]
    return {
        "threshold": threshold,
        "median_rerank_s": (
            statistics.median(rerank_times) if rerank_times else None
        ),
        "lowest_answerable_top": lowest_answerable,
        "highest_unanswerable_top": highest_unanswerable,
        "gap": gap,
        "threshold_inside_gap": (
            gap is not None
            and highest_unanswerable < threshold <= lowest_answerable
        ),
        "false_refusals": [
            r["id"] for r in rows if r["answerable"] and r["refused"]
        ],
        "answered_unanswerable": [
            r["id"] for r in rows if not r["answerable"] and not r["refused"]
        ],
    }


def to_markdown(rows: list[dict], summary: dict) -> str:
    def fmt(value: float | None) -> str:
        return "-" if value is None else f"{value:.3f}"

    lines = [
        "| id | answerable | refused | passed | top cosine | top rerank |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {row['answerable']} | {row['refused']} | "
            f"{row['passed']} | {fmt(row['top_similarity'])} | "
            f"{fmt(row['rerank_top'])} |"
        )
    lines += [
        "",
        f"- threshold: {summary['threshold']}",
        f"- lowest top cosine, answerable: {fmt(summary['lowest_answerable_top'])}",
        (
            "- highest top cosine, unanswerable: "
            f"{fmt(summary['highest_unanswerable_top'])}"
        ),
        f"- gap: {summary['gap']}",
        f"- median rerank time (s): {fmt(summary['median_rerank_s'])}",
        f"- threshold inside the gap: {summary['threshold_inside_gap']}",
        f"- false refusals: {summary['false_refusals'] or 'none'}",
        (
            "- unanswerable questions answered: "
            f"{summary['answered_unanswerable'] or 'none'}"
        ),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--threshold", type=float, default=0.29)
    args = parser.parse_args(argv)
    report = json.loads(args.report.read_text(encoding="utf-8"))
    log_lines = args.log.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()
    try:
        rows = build_rows(report["results"], parse_log_lines(log_lines))
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2
    print(to_markdown(rows, summarize(rows, args.threshold)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
