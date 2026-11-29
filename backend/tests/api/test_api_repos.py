import pytest

from app.services.models import RepoStatus

URL = "https://github.com/pallets/flask"


def test_create_returns_202_and_pending_status(client):
    response = client.post("/api/repos", json={"url": URL})
    assert response.status_code == 202
    assert response.json()["repo_id"] == "repo-1"
    assert response.json()["status"] == "pending"


@pytest.mark.parametrize(
    "url",
    [URL, f"{URL}/", f"{URL}.git", f"  {URL}  "],
)
def test_valid_url_variants_are_accepted_and_normalized(client, url):
    response = client.post("/api/repos", json={"url": url})
    assert response.status_code == 202
    detail = client.get(f"/api/repos/{response.json()['repo_id']}").json()
    assert (detail["owner"], detail["name"]) == ("pallets", "flask")


@pytest.mark.parametrize(
    "url",
    [
        "not a url",
        "https://gitlab.com/pallets/flask",
        "https://github.com/pallets",
        "http://github.com/pallets/flask",
        "javascript:alert(1)",
    ],
)
def test_invalid_urls_return_400(client, url):
    response = client.post("/api/repos", json={"url": url})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_repo_url"


def test_missing_url_is_validation_error(client):
    response = client.post("/api/repos", json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_duplicate_submission_reuses_record_and_does_not_start_another_job(
    client, pipeline
):
    first = client.post("/api/repos", json={"url": URL})
    second = client.post("/api/repos", json={"url": f"{URL}.git"})
    assert second.status_code == 202
    assert second.json()["repo_id"] == first.json()["repo_id"]
    assert len(pipeline.calls) == 1


def test_status_has_commit_and_ingestion_counts(client):
    repo_id = client.post("/api/repos", json={"url": URL}).json()["repo_id"]
    response = client.get(f"/api/repos/{repo_id}")
    assert response.json() == {
        "repo_id": repo_id,
        "owner": "pallets",
        "name": "flask",
        "status": "ready",
        "commit_sha": "a1b2c3d",
        "file_count": 12,
        "chunk_count": 87,
        "error": None,
    }


def test_unknown_repo_is_404_json_error(client):
    response = client.get("/api/repos/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "repo_not_found"


def test_background_lifecycle_is_recorded(client, store):
    repo_id = client.post("/api/repos", json={"url": URL}).json()["repo_id"]
    assert store.history[repo_id] == [
        RepoStatus.PENDING,
        RepoStatus.INGESTING,
        RepoStatus.READY,
    ]


def test_unexpected_pipeline_failure_is_public_safe(client, pipeline):
    pipeline.error = RuntimeError("secret path and traceback")
    repo_id = client.post("/api/repos", json={"url": URL}).json()["repo_id"]
    body = client.get(f"/api/repos/{repo_id}").json()
    assert body["status"] == "failed"
    assert body["error"] == "Ingestion failed unexpectedly. Please retry in a moment."
    assert "secret" not in body["error"]


def test_retry_only_runs_failed_repo(client, pipeline):
    pipeline.error = RuntimeError("network down")
    repo_id = client.post("/api/repos", json={"url": URL}).json()["repo_id"]
    pipeline.error = None
    response = client.post(f"/api/repos/{repo_id}/retry")
    assert response.status_code == 202
    assert response.json() == {"repo_id": repo_id, "status": "pending"}
    assert client.get(f"/api/repos/{repo_id}").json()["status"] == "ready"
    assert len(pipeline.calls) == 2


def test_retry_ready_repo_is_rejected(client):
    repo_id = client.post("/api/repos", json={"url": URL}).json()["repo_id"]
    response = client.post(f"/api/repos/{repo_id}/retry")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "retry_not_allowed"


@pytest.mark.parametrize("status", [RepoStatus.PENDING, RepoStatus.INGESTING])
def test_retry_in_flight_repo_is_rejected(client, store, pipeline, status):
    record, _ = store.create_or_get("octo", "cat")
    store.set_status(record.repo_id, status)
    response = client.post(f"/api/repos/{record.repo_id}/retry")
    assert response.status_code == 409
    assert pipeline.calls == []


def test_retry_unknown_repo_is_404(client):
    response = client.post("/api/repos/missing/retry")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "repo_not_found"
