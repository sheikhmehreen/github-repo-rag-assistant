from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_repo_service
from app.api.errors import register_error_handlers
from app.main import app


def test_unknown_route_uses_standard_error_shape(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == "http_404"


def test_wrong_method_uses_standard_error_shape(client):
    response = client.delete("/api/repos/abc")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http_405"


def test_validation_error_lists_offending_fields(client):
    response = client.post("/api/repos", json={"url": 123})
    body = response.json()["error"]
    assert response.status_code == 422
    assert body["code"] == "validation_error"
    assert body["details"][0]["field"] == "url"


def test_unexpected_errors_are_generic_and_do_not_leak_secrets(monkeypatch):
    class ExplodingService:
        def get(self, _repo_id):
            raise RuntimeError("db password hunter2 leaked")

    monkeypatch.setitem(
        app.dependency_overrides, get_repo_service, lambda: ExplodingService()
    )
    safe_client = TestClient(app, raise_server_exceptions=False)
    response = safe_client.get("/api/repos/abc")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text


def test_error_handlers_can_be_registered_on_a_fresh_app():
    application = FastAPI()
    register_error_handlers(application)

    @application.get("/boom")
    def boom():
        raise RuntimeError("secret")

    response = TestClient(application, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Something went wrong on our side.",
        }
    }
