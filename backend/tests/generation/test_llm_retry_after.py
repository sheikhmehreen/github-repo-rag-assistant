import httpx
import pytest

from app.generation import llm_client
from app.generation.errors import LLMRateLimitError
from app.generation.llm_client import HostedLLMClient, retry_after_seconds

OK = {"choices": [{"message": {"content": "hi"}}]}


def _client(responses):
    queue = iter(responses)
    return HostedLLMClient(
        base_url="http://llm",
        model="m",
        timeout=2,
        retries=2,
        max_output_tokens=32,
        api_key="k",
        transport=httpx.MockTransport(lambda _request: next(queue)),
    )


@pytest.fixture
def sleeps(monkeypatch):
    seen = []
    monkeypatch.setattr(llm_client.time, "sleep", seen.append)
    return seen


def test_waits_as_long_as_the_provider_asks(sleeps):
    client = _client(
        [
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json=OK),
        ]
    )
    assert client.generate("s", "u") == "hi"
    assert sleeps == [7.0]


def test_long_wait_is_returned_to_the_caller(sleeps):
    client = _client([httpx.Response(429, headers={"Retry-After": "90"})])
    with pytest.raises(LLMRateLimitError) as error:
        client.generate("s", "u")
    assert error.value.status_code == 429
    assert error.value.headers == {"Retry-After": "90"}
    assert sleeps == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("soon", None),
        ("nan", None),
        ("-5", 0.0),
        ("3", 3.0),
        ("Wed, 21 Oct 2015 07:28:00 GMT", 0.0),
    ],
)
def test_header_parsing(value, expected):
    assert retry_after_seconds(value) == expected
