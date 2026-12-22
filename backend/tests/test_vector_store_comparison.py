import pytest

from app.retrieval.vector_store import CollectionNotFoundError
from scripts.compare_vector_stores import overlap
from scripts.faiss_store import FaissVectorStore


def test_overlap():
    assert overlap(["a", "b"], ["b", "c"]) == 0.5
    assert overlap([], ["a"]) == 0.0


def test_missing_collection_raises():
    with pytest.raises(CollectionNotFoundError):
        FaissVectorStore().search("none", [1.0, 0.0])


def test_unequal_inputs_raise():
    with pytest.raises(ValueError):
        FaissVectorStore().add_chunks("c", ["a"], [], [], [])


def test_faiss_returns_nearest_first():
    pytest.importorskip("faiss")
    store = FaissVectorStore()
    store.add_chunks("c", ["x", "y"], ["X", "Y"], [[1, 0], [0, 1]], [{}, {}])
    hits = store.search("c", [0.9, 0.1], top_k=5)
    assert [hit.chunk_id for hit in hits] == ["x", "y"]
