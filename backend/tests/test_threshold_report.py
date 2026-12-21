import json

import pytest

from scripts.threshold_report import build_rows, parse_log_lines, summarize


def _line(
    top,
    rerank=None,
    message="retrieval repo_id=abc fetched=8 passed=3",
    rerank_s=None,
):
    payload = {
        "message": message,
        "top_similarity": top,
        "rerank_top": rerank,
        "rerank_s": rerank_s,
    }
    return "backend-1 | " + json.dumps(payload)


def _result(qid, answerable, refused):
    return {
        "id": qid,
        "answerable": answerable,
        "refused": refused,
        "passed": answerable != refused,
    }


def test_parse_keeps_only_retrieval_lines_and_ignores_docker_prefix():
    lines = [
        _line(0.5),
        "plain text line without json",
        _line(0.1, message="query_timing"),
        "backend-1 | {not valid json",
        _line(0.2),
    ]
    records = parse_log_lines(lines)
    assert [r["top_similarity"] for r in records] == [0.5, 0.2]


def test_rows_must_match_one_to_one():
    with pytest.raises(ValueError):
        build_rows([_result("a", True, False)], [])


def test_summary_finds_the_gap_and_checks_the_threshold():
    results = [
        _result("a1", True, False),
        _result("a2", True, False),
        _result("u1", False, True),
    ]
    records = parse_log_lines([_line(0.60), _line(0.35), _line(0.18)])
    summary = summarize(build_rows(results, records), 0.29)
    assert summary["lowest_answerable_top"] == pytest.approx(0.35)
    assert summary["highest_unanswerable_top"] == pytest.approx(0.18)
    assert summary["gap"] == pytest.approx(0.17)
    assert summary["threshold_inside_gap"] is True
    assert summary["false_refusals"] == []
    assert summary["answered_unanswerable"] == []


def test_summary_flags_a_threshold_outside_the_gap_and_wrong_answers():
    results = [_result("a1", True, True), _result("u1", False, False)]
    records = parse_log_lines([_line(0.28), _line(0.40)])
    summary = summarize(build_rows(results, records), 0.29)
    assert summary["threshold_inside_gap"] is False
    assert summary["false_refusals"] == ["a1"]
    assert summary["answered_unanswerable"] == ["u1"]


def test_questions_without_any_hit_are_ignored_in_the_gap():
    results = [_result("a1", True, False), _result("u1", False, True)]
    records = parse_log_lines([_line(0.5), _line(None)])
    summary = summarize(build_rows(results, records), 0.29)
    assert summary["highest_unanswerable_top"] is None
    assert summary["gap"] is None
    assert summary["threshold_inside_gap"] is False


def test_median_rerank_time_ignores_questions_that_were_not_reranked():
    results = [_result("a1", True, False)] * 3
    records = parse_log_lines(
        [_line(0.5, rerank_s=0.2), _line(0.5, rerank_s=0.6), _line(0.5)]
    )
    summary = summarize(build_rows(results, records), 0.29)
    assert summary["median_rerank_s"] == pytest.approx(0.4)
