import json
from pathlib import Path

import pytest

from app.retrieval.overview import (
    FileTree,
    OverviewLoader,
    is_overview_question,
    merge_chunks,
    pick_readme,
)
from app.retrieval.retriever import RetrievedChunk

QUESTIONS = Path(__file__).parents[1] / "eval" / "questions.json"


@pytest.mark.parametrize(
    "question",
    [
        "What does this repo do?",
        "Give me an overview of the project",
        "How is the codebase structured?",
        "what is this project about",
        "Show the folder structure",
    ],
)
def test_overview_questions_are_detected(question):
    assert is_overview_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "What does the app do when login fails?",
        "What does the library return on error?",
        "What does this package export from __init__?",
    ],
)
def test_specific_questions_are_not_overview_questions(question):
    assert not is_overview_question(question)


def test_none_of_the_25_evaluation_questions_is_an_overview_question():
    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    assert [q["id"] for q in items if is_overview_question(q["question"])] == []


def test_tree_puts_folders_first_and_collapses_deep_folders():
    tree = FileTree(["README.md", "src/a.py", "src/pkg/b.py", "src/pkg/c.py"])
    assert tree.render(max_depth=2) == "src/\n  pkg/ (2 files)\n  a.py\nREADME.md"


def test_tree_cuts_long_listings():
    tree = FileTree([f"f{i:02}.py" for i in range(10)])
    lines = tree.render(max_lines=3).splitlines()
    assert len(lines) == 4 and lines[-1] == "... (7 more)"


def test_pick_readme_prefers_the_root_file():
    assert pick_readme(["docs/README.md", "README.rst", "a.py"]) == "README.rst"
    assert pick_readme(["a.py"]) is None


def test_merge_puts_first_group_first_and_drops_duplicates():
    a = RetrievedChunk("x", "README.md", 1, 5, 1.0)
    b = RetrievedChunk("x", "README.md", 1, 5, 0.4)
    c = RetrievedChunk("y", "app.py", 1, 5, 0.5)
    assert merge_chunks([a], [c, b]) == [a, c]


class BrokenSource:
    def paths(self, repo_id):
        raise RuntimeError("chroma down")


def test_loader_returns_none_when_the_source_fails():
    assert OverviewLoader(BrokenSource()).load("repo") is None
