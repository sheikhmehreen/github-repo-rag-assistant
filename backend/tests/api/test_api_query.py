from app.core.config import get_settings


def test_query_returns_answer_and_structured_sources(client):
    repo_id = client.post(
        "/api/repos", json={"url": "https://github.com/pallets/flask"}
    ).json()["repo_id"]
    response = client.post(
        f"/api/repos/{repo_id}/query", json={"question": "How does routing work?"}
    )
    assert response.status_code == 200
    assert response.json() == {
        "answer": "Echo: How does routing work?",
        "sources": [
            {
                "path": "src/app.py",
                "snippet": "def main(): ...",
                "start_line": 10,
                "end_line": 24,
                "score": 0.83,
            }
        ],
    }


def test_query_on_unknown_repo_is_404(client):
    response = client.post("/api/repos/nope/query", json={"question": "hi"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "repo_not_found"


def test_query_on_pending_repo_is_409(client, store):
    record, _ = store.create_or_get("octo", "cat")
    response = client.post(
        f"/api/repos/{record.repo_id}/query", json={"question": "hi"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "repo_not_ready"


def test_question_length_limit_is_enforced(client):
    repo_id = client.post(
        "/api/repos", json={"url": "https://github.com/pallets/flask"}
    ).json()["repo_id"]
    question = "x" * (get_settings().max_question_length + 1)
    response = client.post(f"/api/repos/{repo_id}/query", json={"question": question})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "question_too_long"


def test_question_at_the_limit_is_accepted(client):
    repo_id = client.post(
        "/api/repos", json={"url": "https://github.com/pallets/flask"}
    ).json()["repo_id"]
    question = "x" * get_settings().max_question_length
    response = client.post(f"/api/repos/{repo_id}/query", json={"question": question})
    assert response.status_code == 200


def test_query_on_failed_repo_is_409(client, pipeline):
    pipeline.error = RuntimeError("internal details")
    repo_id = client.post(
        "/api/repos", json={"url": "https://github.com/pallets/flask"}
    ).json()["repo_id"]
    response = client.post(f"/api/repos/{repo_id}/query", json={"question": "hi"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "repo_not_ready"


def test_empty_question_is_a_validation_error(client):
    repo_id = client.post(
        "/api/repos", json={"url": "https://github.com/pallets/flask"}
    ).json()["repo_id"]
    response = client.post(f"/api/repos/{repo_id}/query", json={"question": "   "})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
