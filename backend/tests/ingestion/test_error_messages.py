import pytest

from app.ingestion.error_messages import GENERIC, public_ingestion_error


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("[embed] overall deadline of 300s exceeded", "time limit"),
        ("[chunk] more than 20000 chunks", "too large"),
        ("[limits] repository is 9 KB, the limit is 1 KB", "too large"),
        ("[filter] no indexable files found", "No readable"),
        (
            "[extract] ArchiveLimitExceededError: Archive contains more files than allowed.",
            "more files than allowed",
        ),
        ("[store] RuntimeError: secret/path", "search index step"),
    ],
)
def test_messages(stored, expected):
    assert expected in public_ingestion_error(stored)


def test_raw_exception_text_is_hidden():
    assert "secret" not in public_ingestion_error("[embed] OSError: secret")


@pytest.mark.parametrize("stored", [None, "", "unexpected"])
def test_unknown_detail_is_generic(stored):
    assert public_ingestion_error(stored) == GENERIC
