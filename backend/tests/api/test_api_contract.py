"""Public API contract checks using only the in-memory service fixtures."""

import pytest


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        "https://gitlab.com/o/r",
        "https://github.com.evil.com/o/r",
        "https://github.com/o",
        "ftp://github.com/o/r",
    ],
)
def test_invalid_repository_url_returns_client_error(client, url):
    response = client.post("/api/repos", json={"url": url})
    assert response.status_code == (422 if not url else 400)
    assert response.json()["error"]["code"]


def test_missing_url_and_malformed_json_return_validation_errors(client):
    assert client.post("/api/repos", json={}).status_code == 422
    response = client.post(
        "/api/repos", content="{bad", headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"]


def test_unknown_repository_and_empty_query_have_stable_error_shapes(client):
    missing = client.get("/api/repos/missing")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"]
    empty = client.post("/api/repos/missing/query", json={"question": " "})
    assert empty.status_code == 422
    assert empty.json()["error"]["code"]
