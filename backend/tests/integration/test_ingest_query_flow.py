"""Opt-in live API flow test; it needs GitHub, local storage, and a working LLM."""

from __future__ import annotations

import os
import time

import httpx
import pytest

pytestmark = pytest.mark.integration
BASE_URL = os.getenv("INTEGRATION_BASE_URL", "http://127.0.0.1:8000")
REPO_URL = "https://github.com/kennethreitz/records"


@pytest.fixture(scope="module")
def client():
    if os.getenv("RUN_INTEGRATION") != "1":
        pytest.skip("set RUN_INTEGRATION=1 to use the live service")
    with httpx.Client(base_url=BASE_URL, timeout=httpx.Timeout(240)) as session:
        yield session


@pytest.fixture(scope="module")
def repo_id(client):
    response = client.post("/api/repos", json={"url": REPO_URL})
    response.raise_for_status()
    repo_id = response.json()["repo_id"]
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        status = client.get(f"/api/repos/{repo_id}")
        status.raise_for_status()
        value = status.json()["status"]
        if value == "ready":
            return repo_id
        if value == "failed":
            pytest.fail(f"repository ingestion failed: {status.json().get('error')}")
        time.sleep(1)
    pytest.fail("repository ingestion did not become ready within 600 seconds")


@pytest.mark.timeout(240)
def test_query_returns_answer_and_source_paths(client, repo_id):
    response = client.post(
        f"/api/repos/{repo_id}/query",
        json={"question": "Which class represents a single row returned by a query?"},
    )
    response.raise_for_status()
    payload = response.json()
    assert payload["answer"].strip()
    assert payload["sources"]
    assert all(source.get("path") for source in payload["sources"])


def test_unknown_repository_query_is_not_found(client):
    response = client.post(
        "/api/repos/does-not-exist/query", json={"question": "hello"}
    )
    assert response.status_code == 404
