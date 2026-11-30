from types import SimpleNamespace

import pytest

from app.core.rate_limit import SlidingWindowLimiter


@pytest.fixture
def tight_limits(monkeypatch):
    monkeypatch.setattr(
        "app.core.rate_limit.get_settings",
        lambda: SimpleNamespace(
            rate_limit_ingest_per_minute=2,
            rate_limit_query_per_minute=2,
        ),
    )


def test_ingestion_limit_returns_429_and_retry_after(client, tight_limits):
    for index in range(2):
        response = client.post(
            "/api/repos", json={"url": f"https://github.com/o/r{index}"}
        )
        assert response.status_code == 202
    blocked = client.post("/api/repos", json={"url": "https://github.com/o/r9"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) >= 1


def test_query_limit_returns_429(client, tight_limits):
    repo_id = client.post("/api/repos", json={"url": "https://github.com/o/r"}).json()[
        "repo_id"
    ]
    for _ in range(2):
        assert (
            client.post(
                f"/api/repos/{repo_id}/query", json={"question": "hi"}
            ).status_code
            == 200
        )
    blocked = client.post(f"/api/repos/{repo_id}/query", json={"question": "hi"})
    assert blocked.status_code == 429


def test_status_polling_is_not_rate_limited(client, tight_limits):
    repo_id = client.post("/api/repos", json={"url": "https://github.com/o/r"}).json()[
        "repo_id"
    ]
    responses = [client.get(f"/api/repos/{repo_id}").status_code for _ in range(20)]
    assert set(responses) == {200}


def test_limiter_window_and_client_keys_are_independent():
    now = [0.0]
    limiter = SlidingWindowLimiter(clock=lambda: now[0])
    assert limiter.check("a", 1, 60) is None
    assert limiter.check("a", 1, 60) == 60
    assert limiter.check("b", 1, 60) is None
    now[0] = 61
    assert limiter.check("a", 1, 60) is None
