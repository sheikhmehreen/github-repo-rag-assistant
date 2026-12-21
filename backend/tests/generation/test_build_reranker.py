from app.core.config import Settings
from app.generation.query_service import build_reranker


class FakeReranker:
    def __init__(self, model_name, batch_size):
        self.model_name = model_name
        self.batch_size = batch_size
        self.warmed = False

    def warm_up(self):
        self.warmed = True

    def score(self, question, texts):
        return [0.0 for _ in texts]


class MissingModel(FakeReranker):
    def warm_up(self):
        raise OSError("model files are not available offline")


def test_no_reranker_is_built_when_the_switch_is_off():
    settings = Settings(_env_file=None, rerank_enabled=False)
    assert build_reranker(settings, factory=FakeReranker) is None


def test_reranker_is_built_with_settings_and_warmed_up():
    settings = Settings(
        _env_file=None,
        rerank_enabled=True,
        rerank_model_name="my/model",
    )
    reranker = build_reranker(settings, factory=FakeReranker)
    assert reranker.model_name == "my/model"
    assert reranker.batch_size == 16
    assert reranker.warmed is True


def test_a_model_that_cannot_load_turns_reranking_off_instead_of_crashing():
    settings = Settings(_env_file=None, rerank_enabled=True)
    assert build_reranker(settings, factory=MissingModel) is None
