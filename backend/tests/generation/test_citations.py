import inspect

from app.generation.citations import CitationBuilder
from app.retrieval.retriever import RetrievedChunk


def test_citations_are_deduplicated_in_source_order():
    chunks = [
        RetrievedChunk("a", "a.py", 1, 4, 0.9),
        RetrievedChunk("b", "a.py", 1, 4, 0.8),
        RetrievedChunk("c", "b.py", 2, 3, 0.7),
    ]
    citations = CitationBuilder().build(chunks)
    assert [citation.label for citation in citations] == ["a.py:1-4", "b.py:2-3"]


def test_citation_preserves_retrieved_path_range_snippet_and_score():
    chunk = RetrievedChunk("source text", "src/app.py", 7, 11, 0.82)

    citation = CitationBuilder().build([chunk])[0]

    assert citation.path == "src/app.py"
    assert citation.start_line == 7
    assert citation.end_line == 11
    assert citation.snippet == chunk.text
    assert citation.score == chunk.similarity


def test_builder_does_not_accept_model_answer():
    assert list(inspect.signature(CitationBuilder.build).parameters) == [
        "self",
        "chunks",
    ]
