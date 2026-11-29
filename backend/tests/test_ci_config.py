"""Guards for the CI workflow (T9.2)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_ci_runs_on_pull_requests_and_is_reusable():
    assert "pull_request:" in CI
    assert "workflow_call:" in CI


def test_ci_has_lint_tests_docker_and_scanning():
    required = (
        "ruff check",
        "pytest",
        "docker/build-push-action",
        "pip-audit",
        "npm audit",
        "dependency-review-action",
    )
    for needle in required:
        assert needle in CI, f"ci.yml is missing: {needle}"


def test_ci_uses_least_privilege_permissions():
    assert "permissions:\n  contents: read" in CI
    assert "packages: write" not in CI
