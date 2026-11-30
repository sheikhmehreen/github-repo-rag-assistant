from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.eval_lib import (
    Question,
    extract_answer,
    extract_citation_paths,
    file_matches,
    is_refusal,
    load_eval_set,
    score_question,
    summarize,
)

QUESTIONS_FILE = Path(__file__).parent / "eval" / "questions.json"


def _question(**overrides) -> Question:
    values = {
        "id": "q1",
        "repo": "o/r",
        "question": "?",
        "answerable": True,
        "expected_files": ("a.py",),
        "expected_keywords": ("foo",),
    }
    values.update(overrides)
    return Question(**values)


def _write(tmp_path: Path, items: list[dict]) -> Path:
    path = tmp_path / "questions.json"
    path.write_text(
        json.dumps(
            {"repos": {"o/r": {"url": "https://github.com/o/r"}}, "questions": items}
        ),
        encoding="utf-8",
    )
    return path


def test_load_rejects_duplicate_question_ids(tmp_path):
    row = {
        "id": "q",
        "repo": "o/r",
        "question": "?",
        "answerable": True,
        "expected_files": ["a.py"],
        "expected_keywords": ["foo"],
    }
    with pytest.raises(ValueError, match="duplicate"):
        load_eval_set(_write(tmp_path, [row, row]))


def test_file_matching_normalizes_suffix_case_and_slashes():
    assert file_matches([r"SRC\Flask\app.py"], ["app.py"])
    assert not file_matches(["src/myapp.py"], ["app.py"])


def test_response_adapters_accept_actual_api_sources_shape():
    payload = {"answer": "yes", "sources": [{"path": "src/a.py"}, {"path": "b.py"}]}
    assert extract_answer(payload) == "yes"
    assert extract_citation_paths(payload) == ["src/a.py", "b.py"]


def test_scoring_requires_file_and_keyword_or_a_refusal():
    good = score_question(_question(), "FOO answer", ["src/a.py"], 0.2)
    assert good.passed and good.retrieval_hit and good.keyword_hit
    assert not score_question(_question(), "wrong", ["src/a.py"], 0.1).passed
    unknown = _question(answerable=False, expected_files=(), expected_keywords=())
    assert score_question(unknown, "I could not find that", [], 0.1).passed
    assert score_question(unknown, "Not found in the repo.", [], 0.1).passed
    assert not score_question(unknown, "It is 42", [], 0.1).passed
    assert is_refusal("I can't determine that")


def test_summary_calculates_target_and_shipped_set_shape():
    good = score_question(_question(), "foo", ["a.py"], 0.1)
    summary = summarize([good], 0.7)
    assert summary["meets_target"] and summary["pass_rate"] == 1
    evaluation = load_eval_set(QUESTIONS_FILE)
    assert len(evaluation.repos) == 3
    assert len(evaluation.questions) == 25
    assert sum(not question.answerable for question in evaluation.questions) == 6
