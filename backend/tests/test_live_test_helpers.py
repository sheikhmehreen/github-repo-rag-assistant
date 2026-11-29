"""Tests for scripts/live_test.py against a fake local API."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import live_test

GOOD_ANSWER = (
    "pip install it. It is a sql database tool. Flask uses jinja and "
    "flask(__name__) with a route. The shell bash basics are covered, "
    "and du and df show disk usage."
)


class _FakeApi(BaseHTTPRequestHandler):
    polls = 0

    def _send(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/repos/1":
            type(self).polls += 1
            state = "ready" if type(self).polls >= 2 else "ingesting"
            self._send(200, {"repo_id": "1", "status": state})
        else:
            self._send(404, {})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/api/repos":
            self._send(202, {"repo_id": "1", "status": "pending"})
        elif self.path == "/api/repos/1/query":
            question = body.get("question", "")
            if any(word in question for word in ("color", "price", "football")):
                self._send(
                    200,
                    {
                        "answer": "I could not find that in the repository.",
                        "sources": [],
                    },
                )
            else:
                sources = [{"path": "README.md", "start_line": 1, "end_line": 1}]
                self._send(200, {"answer": GOOD_ANSWER, "sources": sources})
        else:
            self._send(404, {})

    def log_message(self, *args):
        pass


@pytest.fixture()
def api(monkeypatch):
    _FakeApi.polls = 0
    monkeypatch.setattr(live_test, "POLL_SECONDS", 0.05)
    httpd = HTTPServer(("127.0.0.1", 0), _FakeApi)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def test_pick_returns_first_present_key():
    assert live_test.pick({"repo_id": 7}, ("id", "repo_id")) == 7
    assert live_test.pick({}, ("id",), default="x") == "x"
    assert live_test.pick(None, ("id",)) is None


def test_looks_unanswered_uses_phrases_or_missing_sources():
    assert live_test.looks_unanswered("I could not find that.", [{"path": "a"}])
    assert live_test.looks_unanswered("Some answer", [])
    assert not live_test.looks_unanswered("Some answer", [{"path": "a"}])


def test_run_case_passes_against_a_healthy_api(api):
    case = live_test.CASES[0]
    result = live_test.run_case(api, case, ready_timeout=10, query_timeout=5)
    assert result["ready_s"] is not None
    assert result["passed"] == result["total"] == 3
    assert result["notes"] == []


def test_run_case_reports_a_failed_submit(api, monkeypatch):
    monkeypatch.setattr(live_test, "SUBMIT_PATH", "/missing")
    result = live_test.run_case(
        api, live_test.CASES[0], ready_timeout=2, query_timeout=5
    )
    assert result["ready_s"] is None
    assert "submit failed" in result["notes"][0]
