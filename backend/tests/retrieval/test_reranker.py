import pytest

from app.retrieval.reranker import DEFAULT_RERANK_MODEL, CrossEncoderReranker


def test_default_model_is_the_cross_encoder_from_the_requirements():
    assert DEFAULT_RERANK_MODEL == "cross-encoder/ms-marco-MiniLM-L-6-v2"


def test_batch_size_must_be_positive():
    with pytest.raises(ValueError):
        CrossEncoderReranker(batch_size=0)


def test_empty_input_returns_empty_list_without_loading_the_model():
    reranker = CrossEncoderReranker()
    assert reranker.score("how does login work?", []) == []
    assert reranker._model is None # nothing was downloaded or loaded


def test_scores_are_floats_in_input_order():
    class FakeModel:
        def predict(self, pairs, **kwargs):
            assert pairs == [("q", "a"), ("q", "bb")]
            assert kwargs["show_progress_bar"] is False
            return [0.25, 0.75]

    reranker = CrossEncoderReranker(batch_size=4)
    reranker._model = FakeModel()
    scores = reranker.score("q", ["a", "bb"])
    assert scores == [0.25, 0.75]
    assert all(isinstance(value, float) for value in scores)
