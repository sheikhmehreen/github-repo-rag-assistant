import httpx
import pytest

from app.generation.errors import LLMTimeoutError
from app.generation.llm_client import OllamaLLMClient, usage_fields
from scripts.compare_runs import summarize_run


def make_client(handler):
    return OllamaLLMClient(
        base_url="http://local",
        model="m",
        timeout=2,
        retries=2,
        max_output_tokens=24,
        transport=httpx.MockTransport(handler),
    )


def test_read_timeout_is_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMTimeoutError):
        make_client(handler).generate("s", "u")
    assert len(calls) == 1


def test_connection_error_is_still_retried():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={"message": {"content": "ok"}})

    assert make_client(handler).generate("s", "u") == "ok"
    assert len(calls) == 2


def test_ollama_durations_become_seconds():
    fields = usage_fields(
        {"prompt_eval_count": 900, "prompt_eval_duration": 2_500_000_000},
        ollama=True,
    )
    assert fields["prompt_tokens"] == 900
    assert fields["prompt_s"] == 2.5
    assert fields["answer_s"] is None


def test_run_summary_counts_failures():
    report = {
        "results": [
            {"id": "a", "passed": True, "latency_s": 2.0, "error": None},
            {"id": "b", "passed": False, "latency_s": 4.0, "error": "timeout"},
        ]
    }
    assert summarize_run(report) == {
        "passed": "1/2",
        "median_s": 3.0,
        "errors": 1,
        "failed": ["b"],
    }
