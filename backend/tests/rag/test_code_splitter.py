from app.rag.chunker import RepoChunker
from app.rag.code_splitter import CodeSplitter
from app.rag.models import SourceFile

TWO_FUNCTIONS = (
    "def one():\n    return 1111111111\n\n\ndef two():\n    return 2222222222\n"
)


def test_unsupported_and_broken_files_use_the_fallback() -> None:
    splitter = CodeSplitter()
    assert splitter.split("a.md", "# Title", lambda _: True) is None
    assert splitter.split("a.py", "def f(:\n", lambda _: True) is None


def test_functions_are_not_cut_and_keep_line_numbers() -> None:
    chunker = RepoChunker(chunk_size=60, chunk_overlap=0)
    chunks = chunker.chunk_file("o/r", SourceFile("a.py", TWO_FUNCTIONS))
    assert [c.metadata["start_line"] for c in chunks] == [1, 5]
    assert "return 1111111111" in chunks[0].page_content
    assert "def two" in chunks[1].page_content


def test_large_class_splits_at_methods() -> None:
    text = (
        "class A:\n    def one(self):\n        return 1\n\n"
        "    def two(self):\n        return 2\n"
    )
    blocks = CodeSplitter().split("a.py", text, lambda b: b.count("\n") < 3)
    assert blocks is not None
    assert len(blocks) == 2
    assert "def one" in blocks[0][1]
    assert "def two" in blocks[1][1]
    assert "def one" not in blocks[1][1]


def test_typescript_arrow_functions_are_boundaries() -> None:
    text = "export const a = () => 1;\nexport const b = () => 2;\n"
    blocks = CodeSplitter().split("a.ts", text, lambda b: "\n" not in b)
    assert blocks is not None
    assert [line for line, _ in blocks] == [1, 2]