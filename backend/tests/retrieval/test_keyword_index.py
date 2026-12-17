import pytest

from app.retrieval.keyword_index import SqliteKeywordIndex, build_match_query


@pytest.fixture
def index(tmp_path):
    index = SqliteKeywordIndex(tmp_path / "keywords.db")
    index.add_chunks(
        "repo-1",
        [
            ("README.md", "Use xargs to build command lines", 10, 12),
            ("README.md", "Use grep to search files", 20, 22),
        ],
    )
    return index


def test_exact_term_is_found(index):
    hits = index.search("repo-1", "What does xargs do?", 5)
    assert [hit.start_line for hit in hits] == [10]


def test_repos_are_isolated_and_delete_works(index):
    assert index.search("repo-2", "xargs", 5) == []
    index.delete_repo("repo-1")
    assert index.search("repo-1", "xargs", 5) == []


def test_fts_syntax_in_questions_is_harmless(index):
    assert index.search("repo-1", 'xargs" AND (NEAR *', 5)
    assert build_match_query("what is the ???") == ""


def test_invalid_repo_id_is_rejected(index):
    with pytest.raises(ValueError):
        index.search('x"; DROP TABLE y', "xargs", 5)