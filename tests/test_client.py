"""Client tests against a fake HTTP server (httpx.MockTransport). No network, no API spend.
These prove our handling of each response shape; they do NOT prove live Infero compatibility."""

import json

import httpx
import pytest

from benchmark.client import categorize_status, chat, make_client

OK_BODY = {
    "id": "chatcmpl-123",
    "object": "chat.completion",
    "created": 0,
    "model": "gpt-oss-120b",
    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "42"}}],
    "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
}


def client_for(handler):
    return make_client(
        "https://api.example.test/v1", "sk-test", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_success_reads_usage_text_and_provider_header():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        seen["idem"] = request.headers.get("idempotency-key")
        return httpx.Response(
            200, json=OK_BODY, headers={"x-infero-provider": "deepinfra", "x-infero-balance-usd": "0.4981"}
        )

    r = chat(
        client_for(handler),
        "gpt-oss-120b",
        "hi",
        extra_body={"provider": {"only": ["deepinfra"]}},
        idempotency_key="abc",
    )
    assert r.success and r.text == "42" and r.http_status == 200
    assert (r.input_tokens, r.output_tokens, r.total_tokens) == (12, 3, 15)
    assert r.provider == "deepinfra" and r.balance_usd == pytest.approx(0.4981)
    assert r.request_id == "chatcmpl-123"
    assert seen["body"]["provider"] == {"only": ["deepinfra"]}  # extra_body is merged into the JSON body
    assert seen["idem"] == "abc"


def test_missing_provider_header_is_none():
    r = chat(client_for(lambda req: httpx.Response(200, json=OK_BODY)), "m", "hi")
    assert r.success and r.provider is None


@pytest.mark.parametrize(
    "status,category",
    [
        (401, "auth"),
        (402, "insufficient_balance"),
        (404, "not_found"),
        (429, "rate_limit"),
        (500, "server_error"),
        (503, "server_error"),
    ],
)
def test_http_errors_are_categorized(status, category):
    r = chat(client_for(lambda req: httpx.Response(status, json={"error": {"message": "nope"}})), "m", "hi")
    assert not r.success and r.http_status == status and r.error_category == category


def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    r = chat(client_for(handler), "m", "hi")
    assert not r.success and r.error_category == "timeout"


def test_connection_error():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    r = chat(client_for(handler), "m", "hi")
    assert r.error_category == "connection"


def test_malformed_json_body():
    r = chat(
        client_for(lambda req: httpx.Response(200, content=b"{not json", headers={"content-type": "application/json"})),
        "m",
        "hi",
    )
    assert not r.success and r.error_category == "malformed_response"


def test_missing_usage_leaves_tokens_unknown():
    body = {k: v for k, v in OK_BODY.items() if k != "usage"}
    r = chat(client_for(lambda req: httpx.Response(200, json=body)), "m", "hi")
    assert r.success and r.input_tokens is None and r.output_tokens is None


def test_empty_choices_is_malformed():
    r = chat(client_for(lambda req: httpx.Response(200, json={**OK_BODY, "choices": []})), "m", "hi")
    assert r.error_category == "malformed_response"


def test_empty_content():
    body = {
        **OK_BODY,
        "choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": ""}}],
    }
    r = chat(client_for(lambda req: httpx.Response(200, json=body)), "m", "hi")
    assert r.error_category == "empty_response"


def test_categorize_other_status():
    assert categorize_status(418) == "http_error"
