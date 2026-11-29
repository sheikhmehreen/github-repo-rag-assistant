from threading import Event

from fastapi.testclient import TestClient

from app import main


def test_lifespan_schedules_recovered_ingestion(monkeypatch) -> None:
    started = Event()

    class RecoveryService:
        def recover_interrupted(self) -> list[str]:
            return ["repo-1"]

        def run_ingestion(self, repo_id: str) -> None:
            started.set()

    monkeypatch.setattr(main, "warm_up_embeddings", lambda: None)
    monkeypatch.setattr(main, "get_repo_service", lambda: RecoveryService())

    with TestClient(main.create_app()) as client:
        assert client.get("/health").status_code == 200
        assert started.wait(timeout=2)
