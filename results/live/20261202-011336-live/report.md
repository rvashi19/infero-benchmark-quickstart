# Benchmark report: 20261202-011336-live

- Mode: **live**
- Started: 2026-12-02T01:13:36Z  |  Finished: 2026-12-02T01:21:58Z
- Sample size: 100 prompts x 2 targets (+1 warm-up per target, excluded)
- Order: seeded interleaving (seed 42); concurrency 1; timeout 60.0s; retries 0
- Generation params: temperature 0.0, max_tokens 512

## Pricing used

| Target | Model | Input $/1M | Output $/1M | Source | Read at |
|---|---|---|---|---|---|
| infero-auto | gpt-oss-120b | 0.039 | 0.18 | https://api.infero.xyz/v1/pricing | 2026-12-02T01:13:34Z |
| infero-pinned | gpt-oss-120b | 0.039 | 0.18 | https://api.infero.xyz/v1/pricing | 2026-12-02T01:13:36Z |

## Results

| Target | Success | Median | P95 | Mean | Accuracy | Est. cost total | Avg cost / success | Providers |
|---|---|---|---|---|---|---|---|---|
| infero-pinned | 100.0% | 2,159 ms | 4,533 ms | 2,475 ms | 98.0% | $0.001593 | $0.000016 | deepinfra: 100 |
| infero-auto | 100.0% | 2,159 ms | 4,581 ms | 2,464 ms | 98.0% | $0.001544 | $0.000015 | deepinfra: 100 |

## Limitations

- Small samples: with 5-100 prompts per target, P95 latency rests on very few data points.
- Latency is end-to-end from this machine (network + gateway + provider queue + generation). It varies by location, time of day and provider load.
- Cost is an estimate: reported token usage x published list prices. It is not the billed amount. Cached-token discounts, batch discounts, rebates and top-up fees are not modelled.
- Requests with an unknown price or missing token usage are excluded from cost totals (not counted as $0).
- Accuracy only covers the narrow, deterministic tasks in this dataset. It is not a measure of overall model quality.
- Automatic routing can pick a different provider for each request; the cheapest listed provider is not guaranteed to serve the next one.
- Requests run sequentially (concurrency 1), so throughput under load was not tested.
