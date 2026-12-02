> **SYNTHETIC DEMO DATA: generated offline from a seeded random model. These are NOT measurements.**

# Benchmark report: 20261202-005701-demo

- Mode: **synthetic demo**
- Started: 2026-12-02T00:57:01Z  |  Finished: 2026-12-02T00:57:01Z
- Sample size: 100 prompts x 3 targets (+1 warm-up per target, excluded)
- Order: seeded interleaving (seed 42); concurrency 1; timeout 60.0s; retries 0
- Generation params: temperature 0.0, max_tokens 512

## Pricing used

| Target | Model | Input $/1M | Output $/1M | Source | Read at |
|---|---|---|---|---|---|
| direct | openai/gpt-oss-120b | 0.037 | 0.17 | snapshot:deepinfra_models.json (from https://api.deepinfra.com/v1/openai/models) | 2026-12-02T00:47:25Z |
| infero-auto | gpt-oss-120b | 0.039 | 0.18 | snapshot:pricing.json (from https://api.infero.xyz/v1/pricing) | 2026-12-02T00:47:25Z |
| infero-pinned | gpt-oss-120b | 0.039 | 0.18 | snapshot:pricing.json (from https://api.infero.xyz/v1/pricing) | 2026-12-02T00:47:25Z |

## Results

| Target | Success | Median | P95 | Mean | Accuracy | Est. cost total | Avg cost / success | Providers |
|---|---|---|---|---|---|---|---|---|
| infero-pinned | 98.0% | 725 ms | 1,351 ms | 762 ms | 92.9% | $0.002356 | $0.000024 | deepinfra: 100 |
| infero-auto | 99.0% | 806 ms | 1,468 ms | 874 ms | 88.9% | $0.002414 | $0.000024 | deepinfra: 59, novita: 28, venice: 13 |
| direct | 100.0% | 655 ms | 1,201 ms | 695 ms | 88.0% | $0.002266 | $0.000023 | deepinfra: 100 |

## Compared with `direct` (negative = lower than baseline)

| Target | Cost / success | Median latency | P95 latency |
|---|---|---|---|
| infero-pinned | +6.1% | +10.7% | +12.5% |
| infero-auto | +7.6% | +23.1% | +22.2% |

## Limitations

- Small samples: with 5-100 prompts per target, P95 latency rests on very few data points.
- Latency is end-to-end from this machine (network + gateway + provider queue + generation). It varies by location, time of day and provider load.
- Cost is an estimate: reported token usage x published list prices. It is not the billed amount. Cached-token discounts, batch discounts, rebates and top-up fees are not modelled.
- Requests with an unknown price or missing token usage are excluded from cost totals (not counted as $0).
- Accuracy only covers the narrow, deterministic tasks in this dataset. It is not a measure of overall model quality.
- Automatic routing can pick a different provider for each request; the cheapest listed provider is not guaranteed to serve the next one.
- Requests run sequentially (concurrency 1), so throughput under load was not tested.
