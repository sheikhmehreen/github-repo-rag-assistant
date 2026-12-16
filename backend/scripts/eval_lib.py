"""Pure helpers used by the manual repository evaluation harness."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REFUSAL_MARKERS = (
    "could not find",
    "not found in the repo",
    "not found in the repository",
    "not in the repo",
    "not in the repository",
    "cannot find",
    "unable to find",
    "couldnt find",
    "not mentioned",
    "no mention",
    "no information",
    "not enough information",
    "insufficient information",
    "does not contain",
    "doesnt contain",
    "does not specify",
    "doesnt specify",
    "not covered",
    "isnt covered",
    "not provided",
    "cannot determine",
    "cant determine",
)


@dataclass(frozen=True)
class Question:
    id: str
    repo: str
    question: str
    answerable: bool
    expected_files: tuple[str, ...] = ()
    expected_keywords: tuple[str, ...] = ()
    notes: str = ""


@dataclass(frozen=True)
class EvalSet:
    repos: dict[str, str]
    questions: list[Question]


@dataclass
class Result:
    id: str
    repo: str
    answerable: bool
    passed: bool
    retrieval_hit: bool | None
    keyword_hit: bool | None
    refused: bool | None
    latency_s: float
    answer: str
    cited: list[str]
    error: str | None = None


def load_eval_set(path: Path) -> EvalSet:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    repos = {slug: meta["url"] for slug, meta in raw["repos"].items()}
    questions: list[Question] = []
    seen: set[str] = set()
    for item in raw["questions"]:
        qid = item["id"]
        if qid in seen:
            raise ValueError(f"duplicate question id: {qid}")
        seen.add(qid)
        if item["repo"] not in repos:
            raise ValueError(f"{qid}: unknown repo {item['repo']}")
        files = tuple(item.get("expected_files", ()))
        keywords = tuple(item.get("expected_keywords", ()))
        answerable = bool(item["answerable"])
        if answerable and not (files and keywords):
            raise ValueError(f"{qid}: answerable needs files and keywords")
        if not answerable and (files or keywords):
            raise ValueError(f"{qid}: unanswerable must not list expectations")
        questions.append(
            Question(
                qid,
                item["repo"],
                item["question"],
                answerable,
                files,
                keywords,
                item.get("notes", ""),
            )
        )
    return EvalSet(repos, questions)


def _squash(text: str) -> str:
    return " ".join(text.lower().replace("'", "").replace("’", "").split())


def is_refusal(answer: str) -> bool:
    normalized = _squash(answer)
    return any(marker in normalized for marker in REFUSAL_MARKERS)


def _without_file_list(answer: str) -> str:
    """Drop the app-built file list so paths cannot satisfy a keyword."""
    head, marker, tail = answer.partition("**Files used:**")
    if not marker:
        return answer
    _, gap, rest = tail.partition("\n\n")
    return head + gap + rest


def keyword_hit(answer: str, keywords: tuple[str, ...] | list[str]) -> bool:
    normalized = _squash(answer)
    return any(_squash(word) in normalized for word in keywords)


def _norm_path(path: str) -> str:
    normalized = path.replace("\\", "/").strip().lower()
    return normalized.removeprefix("./").lstrip("/")


def file_matches(cited: list[str], expected: tuple[str, ...] | list[str]) -> bool:
    wanted = [_norm_path(path) for path in expected]
    return any(
        path == target or path.endswith("/" + target)
        for path in map(_norm_path, cited)
        for target in wanted
    )


def extract_answer(payload: dict[str, Any]) -> str:
    return str(payload.get("answer") or "")


def extract_citation_paths(payload: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for source in payload.get("citations") or payload.get("sources") or []:
        if isinstance(source, str):
            paths.append(source)
        elif isinstance(source, dict):
            for key in ("file_path", "path", "file", "source"):
                if isinstance(source.get(key), str):
                    paths.append(source[key])
                    break
    return paths


def score_question(
    question: Question,
    answer: str,
    cited: list[str],
    latency_s: float,
    error: str | None = None,
) -> Result:
    refused = is_refusal(answer) if not error else None
    retrieval = (
        file_matches(cited, question.expected_files)
        if question.answerable and not error
        else None
    )
    keywords = (
        keyword_hit(_without_file_list(answer), question.expected_keywords)
        if question.answerable and not error
        else None
    )
    passed = (
        bool(refused)
        if not question.answerable and not error
        else bool(retrieval and keywords)
        if not error
        else False
    )
    return Result(
        question.id,
        question.repo,
        question.answerable,
        passed,
        retrieval,
        keywords,
        refused,
        round(latency_s, 3),
        answer,
        cited,
        error,
    )


def summarize(results: list[Result], target: float) -> dict[str, Any]:
    answerable = [row for row in results if row.answerable]
    unanswerable = [row for row in results if not row.answerable]
    passed = sum(row.passed for row in results)
    retrieval = [row for row in answerable if row.retrieval_hit is not None]
    per_repo = {}
    for repo in sorted({row.repo for row in results}):
        rows = [row for row in results if row.repo == repo]
        per_repo[repo] = {
            "passed": sum(row.passed for row in rows),
            "total": len(rows),
            "pass_rate": round(sum(row.passed for row in rows) / len(rows), 4)
            if rows
            else 0,
        }
    rate = passed / len(results) if results else 0
    return {
        "total": len(results),
        "passed": passed,
        "pass_rate": round(rate, 4),
        "answerable_pass_rate": round(
            sum(row.passed for row in answerable) / len(answerable), 4
        )
        if answerable
        else 0,
        "unanswerable_pass_rate": round(
            sum(row.passed for row in unanswerable) / len(unanswerable), 4
        )
        if unanswerable
        else 0,
        "retrieval_hit_rate": round(
            sum(bool(row.retrieval_hit) for row in retrieval) / len(retrieval), 4
        )
        if retrieval
        else 0,
        "per_repo": per_repo,
        "target": target,
        "meets_target": rate >= target,
    }


def to_markdown(summary: dict[str, Any], results: list[Result]) -> str:
    lines = [
        f"Overall: {summary['passed']}/{summary['total']} = {summary['pass_rate']:.0%} (target {summary['target']:.0%}) -> {'PASS' if summary['meets_target'] else 'FAIL'}",
        f"Answerable: {summary['answerable_pass_rate']:.0%} | Unanswerable: {summary['unanswerable_pass_rate']:.0%} | Retrieval hit: {summary['retrieval_hit_rate']:.0%}",
        "",
        "| Repo | Passed | Total | Rate |",
        "|---|---:|---:|---:|",
    ]
    for repo, row in summary["per_repo"].items():
        lines.append(
            f"| {repo} | {row['passed']} | {row['total']} | {row['pass_rate']:.0%} |"
        )
    lines.extend(
        [
            "",
            "| Question | Pass | Retrieval | Keyword | Refused | Latency s | Failure |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in results:
        why = row.error or ("failed scoring criteria" if not row.passed else "")
        lines.append(
            f"| {row.id} | {'yes' if row.passed else 'no'} | {row.retrieval_hit} | {row.keyword_hit} | {row.refused} | {row.latency_s:.3f} | {why} |"
        )
    return "\n".join(lines)
