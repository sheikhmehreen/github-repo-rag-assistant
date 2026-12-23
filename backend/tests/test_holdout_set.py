from pathlib import Path

from scripts.eval_lib import load_eval_set

EVAL = Path(__file__).resolve().parent / "eval"


def test_holdout_is_valid_and_separate():
    original = load_eval_set(EVAL / "questions.json")
    holdout = load_eval_set(EVAL / "holdout-questions.json")
    assert len(holdout.questions) == 10
    assert sum(q.answerable for q in holdout.questions) == 7
    seen = {q.question.lower() for q in original.questions}
    assert not seen & {q.question.lower() for q in holdout.questions}
