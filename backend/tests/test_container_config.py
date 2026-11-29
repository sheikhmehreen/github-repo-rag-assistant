"""Static checks that keep the container setup from regressing (T9.1)."""

from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_dockerfile_final_user_is_not_root():
    lines = _text(BACKEND / "Dockerfile").splitlines()
    users = [line.split()[1] for line in lines if line.startswith("USER ")]
    assert users
    assert users[-1] not in {"root", "0"}


def test_dockerfile_uses_cpu_torch_healthcheck_and_entrypoint():
    text = _text(BACKEND / "Dockerfile")
    assert "download.pytorch.org/whl/cpu" in text
    assert "HEALTHCHECK" in text
    assert "ENTRYPOINT" in text


def test_base_images_are_not_latest():
    lines = _text(BACKEND / "Dockerfile").splitlines()
    froms = [line for line in lines if line.startswith("FROM ")]
    assert froms
    assert all(":latest" not in line for line in froms)


def test_entrypoint_has_shebang_and_unix_line_endings():
    raw = (BACKEND / "docker-entrypoint.sh").read_bytes()
    assert raw.startswith(b"#!/bin/sh")
    assert b"\r" not in raw


def test_entrypoint_does_not_trust_unverified_forwarded_client_headers():
    dockerfile = _text(BACKEND / "Dockerfile")
    entrypoint = _text(BACKEND / "docker-entrypoint.sh")
    assert "FORWARDED_ALLOW_IPS=*" not in dockerfile
    assert "--proxy-headers" not in entrypoint


def test_dockerignore_excludes_env_files():
    lines = {line.strip() for line in _text(BACKEND / ".dockerignore").splitlines()}
    assert ".env" in lines


def test_compose_mounts_data_volume_and_embeds_no_secrets():
    yaml = pytest.importorskip("yaml")
    compose = yaml.safe_load(_text(ROOT / "docker-compose.yml"))
    backend = compose["services"]["backend"]
    assert any(str(volume).endswith(":/data") for volume in backend["volumes"])
    env = backend.get("environment", {})
    for secret_name in ("GITHUB_TOKEN", "LLM_API_KEY", "HOSTED_LLM_API_KEY"):
        assert secret_name not in env
