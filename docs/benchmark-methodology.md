# Benchmark methodology

## Question being answered

> For the same prompts and the same open model, how do cost, latency, reliability and answer accuracy compare between calling a provider directly, calling Infero with automatic routing, and calling Infero pinned to that provider?

## Model and provider choice

- **Model:** `gpt-oss-120b`, an open-weight model with a single published version.
- **Direct provider:** DeepInfra (`openai/gpt-oss-120b`). It is listed by Infero as one of this model's routes, and its public model list (`GET https://api.deepinfra.com/v1/openai/models`) publishes per-token prices.
- **Comparability:** both serve the same published weights. Neither side documents its exact serving configuration (quantisation, inference engine version or default reasoning effort), so small output differences are possible. This is listed as a limitation.

`direct` vs `infero-pinned` isolates the gateway hop, because both requests end at DeepInfra. `infero-auto` vs `infero-pinned` isolates the effect of automatic routing.

## Procedure

1. Load the dataset. A smoke or quick run takes an even spread across the categories.
2. Shuffle the prompts with `random.Random(seed)`. For each prompt, shuffle the order of the three targets and send to all three back to back.
3. Send `--warmup` requests per target first (default 1). They are recorded with `warmup=true` and excluded from every metric.
4. For each request: one user message, `temperature=0`, `max_tokens=512`, and a fresh `Idempotency-Key`. Concurrency is 1 and the timeout is 60 s.
5. Record the [fields below](#recorded-fields), evaluate the answer, and estimate the cost.

## Settings

| Setting | Value | Why |
|---|---|---|
| Concurrency | 1 | Measures one request at a time and avoids triggering rate limits; no throughput claims |
| Timeout | 60 s | Long enough for reasoning output; counted as an error category |
| SDK retries | 0 (`max_retries=0`) | Each data point is one real attempt; failures are visible |
| Runner retries | `--retries`, default 0 | Optional; only for 429, 5xx, timeout and connection errors; reuses the same `Idempotency-Key` |
| Caching | not controlled | Providers may cache prompt prefixes. `cached_tokens` is recorded when usage reports it; cost uses the full input price, so it is an upper bound |
| Streaming | off | Latency is time to the full response, not time to first token |

## Recorded fields

`request_id, model, endpoint, provider (x-infero-provider), http_status, latency_ms, input_tokens, output_tokens, total_tokens, cached_tokens, estimated_cost_usd, billed_cost_usd (always empty), balance_usd_after, attempts, success, error_category, error_detail, response_text, correct, eval_detail, timestamp, synthetic`

## Cost

```
estimated_cost = input_tokens × input_price_per_1M / 1e6 + output_tokens × output_price_per_1M / 1e6
```

- Infero price: `price_in` and `price_out` from `GET /v1/pricing` for the model. The assumption, which is not documented either way, is that pinned requests are billed at the same price.
- Direct price: `metadata.pricing.input_tokens` and `output_tokens` from DeepInfra's public model list.
- The price, source URL and read time are written to every report.
- A missing usage or missing price gives `None`, which is excluded and counted in `requests_without_cost`. It is never treated as $0.
- Not modelled: batch discounts, monthly rebates when a provider cuts its price, top-up fees, and cached-token pricing.

## Latency

`time.perf_counter()` measured around the SDK call, covering DNS, TLS, network, gateway, provider queueing and generation. Statistics use successful requests only:

- **mean**: sensitive to outliers;
- **median**: the typical request;
- **P95**: 95% of requests were at least this fast. It uses linear interpolation between the closest ranks (`benchmark/metrics.py::percentile`). With 100 samples, it sits between the 95th and 96th fastest requests, so a single slow request can move it.

## Accuracy

Every prompt has a deterministic check. No model judges another model, and model output is never executed.

| Method | Rule |
|---|---|
| `exact` | Equal after trimming, removing `<think>` blocks and code fences, and Unicode NFC normalisation |
| `normalized` | Equal after NFKC, casefold, collapsed whitespace and stripped trailing punctuation |
| `numeric` | The last number in the reply is within `tolerance` of the expected value |
| `choice` | Normalised reply equals the expected label, and the label is in the allowed set |
| `regex` | Full match of a pattern (for "exactly three words", for example) |
| `json_schema` | Parses as JSON and validates against a JSON Schema |
| `json_fields` | Parses as JSON, and the required fields have the expected values (normalised) |

The 100 prompts cover eight categories, 12 or 13 each: math, code understanding, information extraction, structured JSON, instruction following, classification, basic factual reasoning and Unicode round-trip. They test narrow, checkable skills. **They do not measure overall model intelligence**, and a few points of accuracy difference over 100 prompts is within noise.

The dataset is generated by `scripts/build_dataset.py`. Code-understanding answers are computed by running our own fixed snippets at build time. A test checks that every prompt's `reference` answer passes its own check.

## Custom datasets

Use a JSON file, either `{"prompts": [...]}` or a bare list:

```json
{"id": "MY-01", "category": "math", "prompt": "What is 2+2? Reply with only the number.",
 "method": "numeric", "expected": 4, "tolerance": 0}
```

Other fields: `choices` (for `choice`), `pattern` (for `regex`), `schema` (for `json_schema`) and `reference` (an example answer used by demo mode). IDs must be unique, and an empty file is rejected.

## Reproducing a run

The run's seed, parameters, prices and timestamps are in `summary.json`. Running again with the same seed reproduces the request **order**. Latency, provider choice and model output will vary; that is the nature of live measurement.
