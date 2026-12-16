import sqlite3

from app.database.models import INDEX_VERSION
from app.database.repository import RepoRepository

JOB = {"url": "https://github.com/o/r", "owner": "o", "name": "r", "commit_sha": "abc"}


def ready_repo(path):
    repo = RepoRepository(path)
    record = repo.submit(**JOB).record
    repo.mark_ready(record.repo_id, files_count=1, chunks_count=1)
    return repo


def make_old(path):
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE repos SET index_version = 1")


def test_current_index_is_reused(tmp_path):
    repo = ready_repo(tmp_path / "r.db")

    result = repo.submit(**JOB)

    assert not result.claimed
    assert result.record.index_version == INDEX_VERSION


def test_old_index_is_reingested(tmp_path):
    path = tmp_path / "r.db"
    repo = ready_repo(path)
    make_old(path)

    assert repo.submit(**JOB).claimed


def test_old_index_is_reingested_through_the_api_path(tmp_path):
    path = tmp_path / "r.db"
    repo = ready_repo(path)
    make_old(path)

    _, created = repo.create_api_record("o", "r")

    assert created
