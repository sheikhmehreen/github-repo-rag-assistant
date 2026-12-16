"""Tests for scripts/trigger_deploy.py and scripts/smoke_test.py."""

import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import smoke_test
import trigger_deploy


class _Handler(BaseHTTPRequestHandler):
    calls: ClassVar[list[str]] = []

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self):
        type(self).calls.append(self.path)
        self.send_response(202)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture()
def server():
    _Handler.calls = []
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def test_none_provider_makes_no_call():
    assert (
        trigger_deploy.build_request("none", "https://hook.example/x", "sha-1") is None
    )
    assert trigger_deploy.build_request("", None, None) is None
    assert trigger_deploy.build_request(None, None, None) is None


def test_render_posts_to_the_hook_unchanged():
    hook = "https://hook.example/x?key=k"
    assert trigger_deploy.build_request("render", hook, "sha-1") == ("POST", hook)


def test_northflank_appends_image_tag():
    method, url = trigger_deploy.build_request(
        "northflank", "https://hook.example/x", "sha-abc1234"
    )
    assert method == "POST"
    assert url == "https://hook.example/x?image_tag=sha-abc1234"


def test_northflank_respects_an_existing_query_string():
    _, url = trigger_deploy.build_request(
        "northflank", "https://hook.example/x?token=t", "sha-1"
    )
    assert url == "https://hook.example/x?token=t&image_tag=sha-1"


def test_unknown_provider_and_missing_hook_are_errors():
    with pytest.raises(ValueError):
        trigger_deploy.build_request("heroku", "https://hook.example/x", None)
    with pytest.raises(ValueError):
        trigger_deploy.build_request("render", "", None)


def test_main_never_prints_the_hook_url(monkeypatch, capsys):
    monkeypatch.setenv("DEPLOY_PROVIDER", "render")
    monkeypatch.setenv("DEPLOY_HOOK_URL", "https://hook.example/deploy?key=SUPERSECRET")
    monkeypatch.setattr(sys, "argv", ["trigger_deploy.py", "--dry-run"])
    assert trigger_deploy.main() == 0
    captured = capsys.readouterr()
    assert "SUPERSECRET" not in captured.out + captured.err


def test_call_posts_to_the_hook(server):
    status = trigger_deploy.call("POST", f"{server}/hook?image_tag=sha-1", attempts=1)
    assert status == 202
    assert _Handler.calls == ["/hook?image_tag=sha-1"]


def test_wait_for_ok_returns_the_body(server):
    assert smoke_test.wait_for_ok(f"{server}/health", timeout=5) == "ok"


def test_wait_for_ok_times_out_when_nothing_listens():
    with pytest.raises(TimeoutError):
        smoke_test.wait_for_ok("http://127.0.0.1:9/health", timeout=1, interval=0.2)
