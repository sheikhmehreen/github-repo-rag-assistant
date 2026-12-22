"""Keep unit tests independent of the terminal's environment variables."""

import pytest

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolate_settings_env(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Live tests need the real configuration.
    if request.node.get_closest_marker("integration"):
        return
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
