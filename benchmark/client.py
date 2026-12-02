"""One chat-completion call, measured. Works for any OpenAI-compatible base URL.

We use the SDK's raw-response interface (`with_raw_response`) so we can read HTTP headers such as
`x-infero-provider` (which upstream served the request) and `x-infero-balance-usd`.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass

import httpx
import openai
import pydantic
from openai import OpenAI

INFERO_BASE_URL = "https://api.infero.xyz/v1"
PROVIDER_HEADER = "x-infero-provider"
BALANCE_HEADER = "x-infero-balance-usd"


@dataclass
class CallResult:
    success: bool
    http_status: int | None = None
    latency_ms: float | None = None
    request_id: str | None = None
    provider: str | None = None
    balance_usd: float | None = None
    text: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None
    error_category: str | None = None
    error_detail: str | None = None


def make_client(base_url: str, api_key: str, timeout: float = 60.0, http_client: httpx.Client | None = None) -> OpenAI:
    # max_retries=0: the benchmark measures one attempt per request; the runner owns retry policy.
    return OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0, http_client=http_client)


def categorize_status(status: int) -> str:
    if status == 401 or status == 403:
        return "auth"
    if status == 402:
        return "insufficient_balance"
    if status == 404:
        return "not_found"
    if status == 429:
        return "rate_limit"
    if status in (400, 422):
        return "bad_request"
    if status >= 500:
        return "server_error"
    return "http_error"


def provider_from_headers(headers) -> str | None:
    value = headers.get(PROVIDER_HEADER)
    return value.strip() if value else None


def _float_or_none(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def chat(
    client: OpenAI,
    model: str,
    prompt: str,
    *,
    max_tokens: int = 512,
    temperature: float = 0.0,
    extra_body: dict | None = None,
    idempotency_key: str | None = None,
) -> CallResult:
    """Send one chat completion and return a CallResult. Never raises for API/network errors."""
    headers = {"Idempotency-Key": idempotency_key or str(uuid.uuid4())}
    start = time.perf_counter()
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=temperature,
            extra_body=extra_body,
            extra_headers=headers,
        )
        latency = (time.perf_counter() - start) * 1000
        result = CallResult(
            success=False,
            http_status=raw.http_response.status_code,
            latency_ms=latency,
            provider=provider_from_headers(raw.headers),
            balance_usd=_float_or_none(raw.headers.get(BALANCE_HEADER)),
            request_id=raw.headers.get("x-request-id"),
        )
        try:
            completion = raw.parse()
        except (json.JSONDecodeError, pydantic.ValidationError, openai.APIResponseValidationError, ValueError) as e:
            result.error_category, result.error_detail = "malformed_response", str(e)[:300]
            return result
        if not getattr(completion, "choices", None):
            result.error_category, result.error_detail = "malformed_response", "response has no choices"
            return result
        result.request_id = completion.id or result.request_id
        usage = completion.usage
        if usage is not None:
            result.input_tokens = usage.prompt_tokens
            result.output_tokens = usage.completion_tokens
            result.total_tokens = usage.total_tokens
            details = getattr(usage, "prompt_tokens_details", None)
            result.cached_tokens = getattr(details, "cached_tokens", None) if details else None
        result.text = completion.choices[0].message.content
        if not result.text:
            result.error_category, result.error_detail = "empty_response", "message content was empty"
            return result
        result.success = True
        return result
    except openai.APITimeoutError as e:
        return CallResult(False, latency_ms=_ms(start), error_category="timeout", error_detail=str(e)[:300])
    except openai.APIConnectionError as e:
        return CallResult(False, latency_ms=_ms(start), error_category="connection", error_detail=str(e)[:300])
    except openai.APIStatusError as e:
        return CallResult(
            False,
            http_status=e.status_code,
            latency_ms=_ms(start),
            provider=provider_from_headers(e.response.headers),
            error_category=categorize_status(e.status_code),
            error_detail=str(e.message)[:300],
        )


def _ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000
