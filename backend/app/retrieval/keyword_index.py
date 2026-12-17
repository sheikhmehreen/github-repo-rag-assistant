"""Per-repository BM25 keyword index on SQLite FTS5."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

_REPO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TERM_RE = re.compile(r"[A-Za-z0-9]+")
_MAX_TERMS = 32
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "how", "i", "in", "is", "it", "of", "on", "or", "repo",
        "repository", "the", "this", "to", "use", "used", "what", "when",
        "where", "which", "who", "why", "with",
    }
)


@dataclass(frozen=True)
class KeywordHit:
    text: str
    path: str
    start_line: int
    end_line: int


def build_match_query(question: str) -> str:
    """Turn free text into a safe FTS5 OR query (quoted terms, no operators)."""
    terms = [t for t in _TERM_RE.findall(question.lower()) if t not in _STOPWORDS]
    return " OR ".join(f'"{term}"' for term in list(dict.fromkeys(terms))[:_MAX_TERMS])


def _table(repo_id: str) -> str:
    if not _REPO_ID_RE.fullmatch(repo_id):
        raise ValueError(f"Invalid repo id: {repo_id!r}")
    return "kw_" + repo_id.replace("-", "_")


class SqliteKeywordIndex:
    """One FTS5 table per repository, ranked with BM25."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self._path, timeout=30)
        try:
            with connection:  # commits on success, rolls back on error
                yield connection
        finally:
            connection.close()

    def add_chunks(
        self, repo_id: str, chunks: Sequence[tuple[str, str, int, int]]
    ) -> None:
        """Append (path, text, start_line, end_line) rows."""
        table = _table(repo_id)
        with self._connect() as db:
            db.execute(
                f'CREATE VIRTUAL TABLE IF NOT EXISTS "{table}" USING fts5'
                "(path, text, start_line UNINDEXED, end_line UNINDEXED)"
            )
            db.executemany(f'INSERT INTO "{table}" VALUES (?, ?, ?, ?)', chunks)

    def search(self, repo_id: str, question: str, limit: int) -> list[KeywordHit]:
        table = _table(repo_id)
        query = build_match_query(question)
        if not query or limit <= 0 or not self._path.exists():
            return []
        with self._connect() as db:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = ?", (table,)
            ).fetchone()
            if not exists:
                return []
            rows = db.execute(
                f'SELECT text, path, start_line, end_line FROM "{table}" '
                f'WHERE "{table}" MATCH ? ORDER BY bm25("{table}") LIMIT ?',
                (query, limit),
            ).fetchall()
        return [KeywordHit(r[0], r[1], int(r[2]), int(r[3])) for r in rows]

    def delete_repo(self, repo_id: str) -> None:
        table = _table(repo_id)
        if not self._path.exists():
            return
        with self._connect() as db:
            db.execute(f'DROP TABLE IF EXISTS "{table}"')