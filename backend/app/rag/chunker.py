"""Language-aware splitting of repository files into searchable chunks."""

from collections.abc import Callable
from pathlib import PurePosixPath

from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from app.rag.code_splitter import CodeSplitter
from app.rag.models import SourceFile

_EXTENSION_LANGUAGE: dict[str, Language] = {
    ".py": Language.PYTHON,
    ".js": Language.JS,
    ".jsx": Language.JS,
    ".ts": Language.TS,
    ".tsx": Language.TS,
    ".java": Language.JAVA,
    ".go": Language.GO,
    ".rs": Language.RUST,
    ".md": Language.MARKDOWN,
    ".html": Language.HTML,
    ".cpp": Language.CPP,
    ".cs": Language.CSHARP,
    ".rb": Language.RUBY,
    ".php": Language.PHP,
    ".kt": Language.KOTLIN,
    ".swift": Language.SWIFT,
}

_SPECIAL_TOKENS = 2  # the model adds [CLS] and [SEP]
_MIN_SIZE = 16


class RepoChunker:
    """Split repository files into overlapping chunks with source metadata."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
        count_tokens: Callable[[str], int] | None = None,
        max_tokens: int | None = None,
                code_aware: bool = True,
    ) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and < chunk_size")
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._length = count_tokens or len
        self._max_tokens = max_tokens
        self._code_splitter = CodeSplitter() if code_aware else None
        self._splitters: dict[
            tuple[Language | None, int], RecursiveCharacterTextSplitter
        ] = {}

    def _size_for(self, header: str) -> int:
        """Leave room for the file header and special tokens."""
        if self._max_tokens is None:
            return self._chunk_size
        room = self._max_tokens - self._length(header) - _SPECIAL_TOKENS
        return max(min(self._chunk_size, room), _MIN_SIZE)

    def _splitter_for(
        self, language: Language | None, size: int
    ) -> RecursiveCharacterTextSplitter:
        key = (language, size)
        if key not in self._splitters:
            options = {
                "chunk_size": size,
                "chunk_overlap": min(self._chunk_overlap, size // 2),
                "length_function": self._length,
            }
            self._splitters[key] = (
                RecursiveCharacterTextSplitter(**options)
                if language is None
                else RecursiveCharacterTextSplitter.from_language(language, **options)
            )
        return self._splitters[key]

    def chunk_file(self, repo_id: str, source: SourceFile) -> list[Document]:
        text = source.content.replace("\r\n", "\n")
        if not text.strip():
            return []
        language = _EXTENSION_LANGUAGE.get(PurePosixPath(source.path).suffix.lower())
        header = f"# File: {source.path}\n"
        size = self._size_for(header)
        splitter = self._splitter_for(language, size)

        blocks = None
        if self._code_splitter is not None:
            blocks = self._code_splitter.split(
                source.path, text, lambda block: self._length(block) <= size
            )

        documents: list[Document] = []
        for first_line, block in blocks if blocks is not None else [(1, text)]:
            start = -1
            # LangChain's start index assumes character overlap, so locate pieces.
            for piece in splitter.split_text(block):
                found = block.find(piece, start + 1)
                start = found if found >= 0 else max(start, 0)
                index = len(documents)
                documents.append(
                    Document(
                        page_content=header + piece,
                        metadata={
                            "chunk_id": f"{repo_id}:{source.path}:{index}",
                            "repo_id": repo_id,
                            "path": source.path,
                            "language": language.value if language else "text",
                            "chunk_index": index,
                            "start_line": first_line + block.count("\n", 0, start),
                        },
                    )
                )
        return documents