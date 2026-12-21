import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_reranking_is_off_by_default():
    settings = Settings(_env_file=None)
    assert settings.rerank_enabled is False
    assert settings.rerank_model_name == "cross-encoder/ms-marco-MiniLM-L-6-v2"
    assert settings.rerank_candidates == 20
    assert settings.rerank_batch_size == 16


def test_reranking_can_be_switched_on():
    settings = Settings(_env_file=None, rerank_enabled=True, rerank_candidates=10)
    assert settings.rerank_enabled is True
    assert settings.rerank_candidates == 10


@pytest.mark.parametrize("value", [0, 41])
def test_rerank_candidates_are_bounded(value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, rerank_candidates=value)
