"""The reply when nothing relevant is found (FR-33)."""

from __future__ import annotations

from collections.abc import Sequence

from app.generation.prompt_builder import NOT_FOUND_ANSWER

NARROW_HINT = "Try a narrower question that names a file, function or feature."


class NotFoundMessage:
    """One wording for every not-found reply, with the closest files."""

    def __init__(self, max_files: int = 3) -> None:
        self._max_files = max_files

    def build(self, paths: Sequence[str]) -> str:
        unique = list(dict.fromkeys(path for path in paths if path))
        message = f"{NOT_FOUND_ANSWER} {NARROW_HINT}"
        if not unique:
            return message
        files = "\n".join(
            f"- `{path.replace('`', '_')}`" for path in unique[: self._max_files]
        )
        return f"{message}\n\n**Closest files:**\n{files}"
