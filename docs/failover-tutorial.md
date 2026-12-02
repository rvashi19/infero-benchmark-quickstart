# What Happens When Your LLM Provider Goes Down?

> Everything run in this tutorial is **simulated** in-process by `benchmark/failover.py`. It models the routing controls Infero documents. It is not a test of Infero's production infrastructure, and it never touches a real provider.

## What failover means

An inference provider is a company running GPUs that serve a model behind an API. Providers have bad minutes: overloaded queues, deploys, capacity limits and regional incidents. **Failover** means that when the provider handling your request fails, the request is sent to another provider serving the same model, ideally before your user notices.

Without a gateway, failover is your job: several accounts, several SDK configurations, retry logic, and code to map model ids between providers. Infero documents that it routes "to the cheapest healthy provider; when one degrades the next answers" ([llms-full.txt](https://www.infero.xyz/llms-full.txt)).

## Why it matters

A chat feature calling one provider inherits that provider's uptime. If a provider succeeds 98.4% of the time over 24 hours, as `/status` showed for one provider when this repo's snapshot was taken, then about 1 request in 60 fails. For an agent making 20 calls per task, the chance that at least one call fails is about 1 − 0.984²⁰ ≈ 28%.

## Status codes and what to do

| Code | Meaning | Retry? |
|---|---|---|
| 400 / 422 | Your request is invalid | No. Fix the request; retrying gives the same error |
| 401 | Bad or missing key | No |
| 402 | Infero balance exhausted | No. Top up |
| 404 | Unknown model at this endpoint | No |
| 429 | Rate limited | Yes, after a back-off (respect `Retry-After` if present) |
| 500 / 502 / 503 / 504 | Server or upstream failure | Yes. These are what failover exists for |
| Timeout | No response in time | Yes, but be careful: the first attempt may still be running and billing |

## Retry safety and idempotency keys

A retry after a timeout is risky. The first request may have succeeded upstream, so retrying can charge you twice. Infero documents an `Idempotency-Key` request header: "a retried request is settled once." This benchmark generates one key per logical request and reuses it on every retry (`benchmark/runner.py`).

```python
client.chat.completions.create(..., extra_headers={"Idempotency-Key": "order-1234-summary"})
```

## Pinning and fallbacks

Infero's documented request extension:

```python
extra_body = {"provider": {"only": ["deepinfra"], "allow_fallbacks": False}}
```

| Setting | Behaviour |
|---|---|
| (nothing) | Infero chooses a provider and may fail over |
| `only: ["deepinfra"]` | Only these providers are eligible |
| `allow_fallbacks: false` | If the chosen provider fails, return the error instead of trying another |

Pin a provider when you need a specific provider for compliance, a data-residency agreement, reproducibility, or a fair benchmark. The cost is that you also take on that provider's outages.

## Run the simulation

```bash
python -m benchmark.cli failover
```

The simulation has three providers: A ($0.037/1M input, the cheapest), B and C.

1. **Auto routing, A returns 503.** A fails (503, retryable), then B succeeds. Final status 200.
2. **Pinned to A, fallbacks disabled.** A fails, and the 503 is returned to you.
3. **`only` A and B, fallbacks allowed.** A fails, then B succeeds. C is never tried.
4. **A returns 429, B is too slow.** A is rate limited, B exceeds the 10 s timeout, then C succeeds.
5. **400 Bad Request.** Not retryable, so no fallback happens. The error is yours to fix.

The same journeys are drawn in the dashboard's *Failover (simulated)* tab and covered by `tests/test_failover.py`.

```mermaid
flowchart LR
    R[Request] --> A[sim-provider-a<br/>503]
    A -->|retryable + fallbacks allowed| B[sim-provider-b<br/>200]
    B --> OK[Response]
    A -.->|allow_fallbacks=false| ERR[503 returned to caller]
```

## Timeouts in your own code

- Set a client timeout, for example `OpenAI(timeout=60)`. The OpenAI SDK default is long.
- Keep the gateway's failover and your own retries from multiplying. If you retry 3 times and the gateway tries 3 providers each time, one user action can turn into 9 upstream attempts.
- For user-facing chat, consider streaming so users see progress, with a shorter timeout for the first token.

## What verifying production failover would take

A real verification needs a provider that actually fails. The simulation can't prove anything about Infero itself. Safe options:

1. **Observe, don't cause.** Run a long, low-rate benchmark with `infero-auto` and record `x-infero-provider` and errors. Compare against `/status` for the same window. If a provider degrades and requests move to another provider while your error rate stays low, that is evidence of failover.
2. **Ask the vendor.** A sandbox or fault-injection flag from Infero would allow a controlled test. None is documented today.
3. **A pinned contrast.** Run `infero-pinned` with `allow_fallbacks: false` next to `infero-auto` over the same period. Errors that appear only on the pinned target suggest that the auto route recovered.

Never try to cause an outage at a real provider, for example by flooding it with requests. That harms other customers and probably breaks their terms of service.
