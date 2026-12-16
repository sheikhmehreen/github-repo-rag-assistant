"""The fixed Markdown shape of every answer (FR-32)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.generation.citations import Citation

FORMAT_INSTRUCTIONS = (
    "Write every supported answer in this Markdown shape:\n"
    "**Answer:** one or two sentences that answer directly.\n\n"
    "**Steps:**\n"
    "1. one short step per line explaining how it works.\n\n"
    "Put code in fenced blocks and copy it only from the context. Do not list files; "
    "the application adds them. If only part of the question is unsupported, end with "
    "one line starting 'Not found in the repo:' that names the missing part."
)

_ANSWER_LABEL = re.compile(r"^[\s*_#>]*answer[\s*_]*:[*_]*\s*", re.IGNORECASE)
_MODEL_FILE_LIST = re.compile(
    r"^(?:(?:#{1,6} *|\*\*)(?:files|sources|citations)\b|files used *:)"
    r".*?(?=^\**not found in the repo:|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_MISSING_LINE = re.compile(
    r"^\**not found in the repo:\**[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE
)


class AnswerTemplate:
    """Turn raw model text into the fixed answer layout."""

    def is_refusal(self, raw: str, sentinel: str) -> bool:
        cleaned = _ANSWER_LABEL.sub("", raw.strip()).lstrip("*_#> ")
        return cleaned.casefold().startswith(sentinel.casefold())

    def render(self, raw: str, citations: Sequence[Citation]) -> str | None:
        """Return the formatted answer, or None if the model gave no answer."""
        text = _MODEL_FILE_LIST.sub("", raw.strip())
        missing = [m.strip() for m in _MISSING_LINE.findall(text) if m.strip()]
        body = _ANSWER_LABEL.sub("", _MISSING_LINE.sub("", text).strip()).strip()
        if not body:
            return None
        if body.count("```") % 2:  # output cut off inside a code block
            body += "\n```"
        separator = "\n\n" if body.startswith(("`", "-", "1.", "**", "#")) else " "
        files = "\n".join(f"- `{c.label.replace('`', '_')}`" for c in citations)
        parts = [f"**Answer:**{separator}{body}", f"**Files used:**\n{files}"]
        if missing:
            parts.append(f"**Not found in the repo:** {' '.join(missing)}")
        return "\n\n".join(parts)
