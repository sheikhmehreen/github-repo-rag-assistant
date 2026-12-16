import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_unused_settings_are_removed():
    for name in (
        "max_repo_size_mb",
        "max_question_length",
        "retrieval_score_threshold",
        "repo_download_timeout_seconds",
        "llm_model",
        "llm_base_url",
    ):
        assert name not in Settings.model_fields


def test_download_timeout_cannot_exceed_ingestion_timeout():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            download_timeout_seconds=61,
            ingestion_timeout_seconds=60,
        )
