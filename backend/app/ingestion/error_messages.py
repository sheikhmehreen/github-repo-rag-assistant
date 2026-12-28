"""Turn stored ingestion failure details into safe messages for users."""

import re

_DETAIL = re.compile(r"^\[(\w+)\] (?:(\w+): )?(.*)$", re.DOTALL)

# These errors only carry fixed messages written by us.
_SAFE_KINDS = {
    "ArchiveLimitExceededError",
    "UnsafeArchiveError",
    "DownloadFailedError",
    "GitHubTimeoutError",
}

_STEP_NAMES = {
    "start": "setup",
    "download": "download",
    "extract": "unpacking",
    "filter": "file selection",
    "read": "file reading",
    "chunk": "text splitting",
    "embed": "embedding",
    "store": "search index",
    "finalize": "saving",
}

GENERIC = "Repository indexing failed. Please retry."


def public_ingestion_error(stored: str | None) -> str:
    match = _DETAIL.match(stored or "")
    if not match:
        return GENERIC
    step, kind, detail = match.groups()
    if kind in _SAFE_KINDS:
        return detail
    if kind is None:
        if "deadline" in detail:
            return "Indexing took longer than the time limit. Try a smaller repository."
        if step == "limits" or "more than" in detail:
            return "This repository is too large to index."
        if detail.startswith("no "):
            return "No readable code or documentation files were found."
    name = _STEP_NAMES.get(step)
    return f"Indexing failed during the {name} step. Please retry." if name else GENERIC
