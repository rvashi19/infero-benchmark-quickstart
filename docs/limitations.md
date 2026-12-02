# Limitations

These are stated openly so that nobody reads more into the numbers than they support.

## Measurement

- **Small samples.** 100 prompts per target is enough to spot large differences, not small ones. P95 latency from 100 samples depends on about 5 requests.
- **One location, one time window.** Latency includes your network path. Results from a laptop in one city at one time of day don't generalise.
- **Sequential only.** There is no test under concurrent load, so nothing is said about throughput or rate-limit headroom.
- **Time to full response.** Streaming time-to-first-token is not measured.
- **Provider-side caching** is not controlled. Repeated runs may be faster or cheaper because of prompt caching.

## Cost

- **Estimates, not bills.** Tokens × list price. Infero exposes your balance (`x-infero-balance-usd`) but not a per-request charge, so `billed_cost_usd` stays empty.
- Not modelled: Infero's batch discount, monthly rebates when providers cut prices, top-up fees (3% + $0.30 at the time of writing), and DeepInfra's discounted cached-token price.
- Pinned Infero requests are assumed to be billed at Infero's sticker price for the model. This is not documented either way.
- Prices change. Every report records the price it used and when it was read.

## Accuracy

- The prompts test narrow, checkable skills, not general model quality.
- Deterministic checks can mark a correct but differently formatted answer as wrong (for example, "The answer is ten.").
- `gpt-oss-120b` is a reasoning model. With a low `max_tokens` it can run out of tokens before answering (`empty_response`). That is reported, not hidden.
- Both sides serve the same open weights, but serving details (quantisation, engine, default reasoning effort) aren't published, so differences in outputs between providers are possible.

## Routing data

- `/status` and `/v1/quality` are Infero's own published numbers. This project displays them; it can't verify them.
- `/v1/quality` returned no results when the snapshot was taken.
- Seeing which provider served a request depends on the `x-infero-provider` header.

## Failover

- The failover demo is a local simulation of the documented controls. It does not reproduce or verify Infero's production routing.

## Tests

- The test suite mocks HTTP. It proves the code handles each response shape correctly; it does **not** prove live compatibility with Infero. The optional `tests/test_live.py` does a minimal live check when enabled.
