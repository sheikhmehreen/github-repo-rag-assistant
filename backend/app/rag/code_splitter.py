"""Split source code at function and class boundaries with tree-sitter."""

from collections.abc import Callable
from functools import lru_cache
from pathlib import PurePosixPath

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

_GRAMMARS = {
    ".py": tree_sitter_python.language,
    ".js": tree_sitter_javascript.language,
    ".jsx": tree_sitter_javascript.language,
    ".ts": tree_sitter_typescript.language_typescript,
    ".tsx": tree_sitter_typescript.language_tsx,
}
_CLASSES = {"class_definition", "class_declaration", "abstract_class_declaration"}
_DEFINITIONS = _CLASSES | {
    "function_definition",
    "function_declaration",
    "generator_function_declaration",
    "method_definition",
    "interface_declaration",
    "type_alias_declaration",
    "enum_declaration",
}
_FUNCTION_VALUES = {"arrow_function", "function_expression"}

Span = tuple[int, int]  # first and last row, both included
Fits = Callable[[str], bool]


@lru_cache(maxsize=8)
def _parser(suffix: str) -> Parser:
    return Parser(Language(_GRAMMARS[suffix]()))


def _unwrap(node: Node) -> Node:
    """Look inside decorators and `export` statements."""
    return (
        node.child_by_field_name("definition")
        or node.child_by_field_name("declaration")
        or node
    )


def _is_definition(node: Node) -> bool:
    inner = _unwrap(node)
    if inner.type == "lexical_declaration":  # const f = () => {}
        values = (c.child_by_field_name("value") for c in inner.named_children)
        return any(v is not None and v.type in _FUNCTION_VALUES for v in values)
    return inner.type in _DEFINITIONS


def _start_row(node: Node) -> int:
    """Include the comment lines directly above a definition."""
    row = node.start_point[0]
    previous = node.prev_named_sibling
    while (
        previous is not None
        and previous.type == "comment"
        and previous.end_point[0] == row - 1
    ):
        row = previous.start_point[0]
        previous = previous.prev_named_sibling
    return row


class CodeSplitter:
    """Turn one source file into blocks that follow its structure."""

    def split(self, path: str, text: str, fits: Fits) -> list[tuple[int, str]] | None:
        """Return (start_line, block) pairs, or None to use the fallback."""
        suffix = PurePosixPath(path).suffix.lower()
        if suffix not in _GRAMMARS:
            return None
        root = _parser(suffix).parse(text.encode("utf-8")).root_node
        if root.has_error:
            return None
        lines = text.split("\n")

        def join(first: int, last: int) -> str:
            return "\n".join(lines[first : last + 1])

        def span_fits(first: int, last: int) -> bool:
            return fits(join(first, last))

        merged: list[Span] = []
        for first, last in self._spans(
            root.named_children, 0, len(lines) - 1, span_fits
        ):
            if merged and span_fits(merged[-1][0], last):
                merged[-1] = (merged[-1][0], last)
            else:
                merged.append((first, last))
        return [
            (first + 1, join(first, last))
            for first, last in merged
            if join(first, last).strip()
        ]

    def _spans(
        self,
        nodes: list[Node],
        first: int,
        last: int,
        fits: Callable[[int, int], bool],
    ) -> list[Span]:
        """Cover rows first..last: one span per definition, plus the gaps."""
        spans: list[Span] = []
        cursor = first
        for node in nodes:
            if not _is_definition(node):
                continue
            start = max(_start_row(node), cursor)
            end = node.end_point[0]
            if end < cursor:
                continue
            if start > cursor:
                spans.append((cursor, start - 1))
            inner = _unwrap(node)
            body = inner.child_by_field_name("body")
            if inner.type in _CLASSES and body is not None and not fits(start, end):
                spans.extend(self._spans(body.named_children, start, end, fits))
            else:
                spans.append((start, end))
            cursor = end + 1
        if cursor <= last:
            spans.append((cursor, last))
        return spans