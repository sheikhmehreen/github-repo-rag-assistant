"""Overview questions: README chunks and a file tree as context (FR-34)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Protocol

from app.retrieval.retriever import RetrievedChunk

logger = logging.getLogger(__name__)

_REPO = r"(?:repo|repository|project|codebase|library|package|app|application)"
_OVERVIEW_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"^\s*what (?:does|is) (?:this|the) {_REPO}(?: do| about)?\s*[?.!]*\s*$",
        rf"\b(?:overview|summary) of (?:this|the) {_REPO}\b",
        rf"\bsummari[sz]e (?:this|the) {_REPO}\b",
        rf"\btell me about (?:this|the) {_REPO}\b",
        r"\b(?:project|repo|repository|code|folder|directory) (?:structure|layout)\b",
        rf"\bhow is (?:this|the) {_REPO} (?:organi[sz]ed|structured)\b",
        r"\bwhat is (?:this|it) about\b",
    )
)


def is_overview_question(question: str) -> bool:
    return any(pattern.search(question) for pattern in _OVERVIEW_PATTERNS)


class FileTree:
    """A tree of folders and files built from flat paths."""

    def __init__(self, paths: Sequence[str]) -> None:
        self._root: dict[str, dict] = {}
        for path in paths:
            node = self._root
            for part in PurePosixPath(path.replace("\\", "/")).parts:
                node = node.setdefault(part, {})

    def render(self, max_lines: int = 60, max_depth: int = 3) -> str:
        lines = list(self._lines(self._root, 0, max_depth))
        if len(lines) > max_lines:
            hidden = len(lines) - max_lines
            lines = lines[:max_lines] + [f"... ({hidden} more)"]
        return "\n".join(lines)

    def _lines(self, node: dict[str, dict], depth: int, max_depth: int):
        order = sorted(node, key=lambda name: (not node[name], name.lower()))
        for name in order:
            children = node[name]
            indent = "  " * depth
            if not children:
                yield f"{indent}{name}"
            elif depth + 1 >= max_depth:
                yield f"{indent}{name}/ ({_count_files(children)} files)"
            else:
                yield f"{indent}{name}/"
                yield from self._lines(children, depth + 1, max_depth)


def _count_files(node: dict[str, dict]) -> int:
    return sum(_count_files(child) if child else 1 for child in node.values())


def pick_readme(paths: Sequence[str]) -> str | None:
    """The README closest to the repo root, if there is one."""
    candidates = [
        path
        for path in paths
        if PurePosixPath(path.replace("\\", "/")).name.casefold().split(".")[0]
        == "readme"
    ]
    return min(
        candidates,
        key=lambda p: (p.replace("\\", "/").count("/"), len(p)),
        default=None,
    )


def merge_chunks(
    first: Sequence[RetrievedChunk], rest: Sequence[RetrievedChunk]
) -> list[RetrievedChunk]:
    seen: set[tuple[str, int]] = set()
    merged: list[RetrievedChunk] = []
    for chunk in (*first, *rest):
        key = (chunk.path, chunk.start_line)
        if key not in seen:
            seen.add(key)
            merged.append(chunk)
    return merged


class OverviewSource(Protocol):
    def paths(self, repo_id: str) -> list[str]: ...

    def readme_chunks(
        self, repo_id: str, path: str, limit: int
    ) -> list[RetrievedChunk]: ...


class ChromaOverviewSource:
    """Read the indexed file paths and README chunks from Chroma."""

    def __init__(self, client: Any, collection_name_for: Callable[[str], str]) -> None:
        self._client = client
        self._name_for = collection_name_for

    def _collection(self, repo_id: str) -> Any:
        return self._client.get_collection(self._name_for(repo_id))

    def paths(self, repo_id: str) -> list[str]:
        result = self._collection(repo_id).get(include=["metadatas"])
        found = {
            str((meta or {}).get("path") or (meta or {}).get("file_path") or "")
            for meta in result["metadatas"] or []
        }
        return sorted(path for path in found if path)

    def readme_chunks(
        self, repo_id: str, path: str, limit: int
    ) -> list[RetrievedChunk]:
        result = self._collection(repo_id).get(
            where={"$or": [{"path": path}, {"file_path": path}]},
            include=["documents", "metadatas"],
        )
        chunks = [
            RetrievedChunk(
                text=document,
                path=path,
                start_line=int(meta["start_line"]),
                end_line=int(meta["end_line"]),
                similarity=1.0,
            )
            for document, meta in zip(
                result["documents"] or [], result["metadatas"] or [], strict=True
            )
        ]
        chunks.sort(key=lambda chunk: chunk.start_line)
        return chunks[:limit]


@dataclass(frozen=True)
class Overview:
    tree: str
    readme: tuple[RetrievedChunk, ...]


class OverviewLoader:
    """Build the overview context; a failure means no overview, not an error."""

    def __init__(
        self,
        source: OverviewSource,
        *,
        readme_chunks: int = 3,
        max_tree_lines: int = 60,
    ) -> None:
        self._source = source
        self._readme_chunks = readme_chunks
        self._max_tree_lines = max_tree_lines

    def load(self, repo_id: str) -> Overview | None:
        try:
            paths = self._source.paths(repo_id)
            if not paths:
                return None
            readme = pick_readme(paths)
            chunks = (
                self._source.readme_chunks(repo_id, readme, self._readme_chunks)
                if readme
                else []
            )
        except Exception:
            logger.exception("overview_failed", extra={"repo_id": repo_id})
            return None
        tree = FileTree(paths).render(self._max_tree_lines)
        return Overview(tree, tuple(chunks))
