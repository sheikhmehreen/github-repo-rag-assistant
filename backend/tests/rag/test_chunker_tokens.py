from app.rag.chunker import RepoChunker
from app.rag.models import SourceFile


def count_words(text: str) -> int:
    return len(text.split())


def test_no_chunk_exceeds_the_token_limit():
    content = "\n".join(f"value_{i} = {i}" for i in range(200))
    chunker = RepoChunker(200, 30, count_words, max_tokens=64)

    chunks = chunker.chunk_file("r", SourceFile("a.py", content))

    assert len(chunks) > 1
    assert all(count_words(c.page_content) + 2 <= 64 for c in chunks)


def test_start_lines_match_the_source():
    lines = [f"value_{i} = {i}" for i in range(200)]
    chunker = RepoChunker(60, 12, count_words)

    chunks = chunker.chunk_file("r", SourceFile("a.py", "\n".join(lines)))

    for chunk in chunks:
        first = chunk.page_content.split("\n")[1]
        assert lines[chunk.metadata["start_line"] - 1].endswith(first)
