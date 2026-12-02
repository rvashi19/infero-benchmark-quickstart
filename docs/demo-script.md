# 90-second demo script

Prepare beforehand: a terminal in the repo with `.venv` active, the dashboard already running (`streamlit run dashboard/app.py`), and a live smoke run already saved. If you have no keys, use the demo run and say so out loud.

| Time | Show | Say |
|---|---|---|
| 0:00–0:15 | `examples/quickstart.py` in the editor | "Moving an OpenAI SDK app to Infero is two lines: the base URL and the key. The model id must be one Infero serves; here it's `gpt-oss-120b`. I use `with_raw_response` so I can read the `x-infero-provider` header and see who served the request." |
| 0:15–0:35 | Terminal: `python -m benchmark.cli run --live --size smoke` (or `run` for the demo) | "The benchmark sends the same prompts to DeepInfra directly, to Infero with auto routing, and to Infero pinned to DeepInfra. Before spending anything it prints the prices, their sources and a worst-case cost, checks my budget and waits for me to type yes. Requests are interleaved with a fixed seed so time-of-day drift affects every target equally." |
| 0:35–0:55 | Dashboard → Overview, then Benchmark comparison | "Here are the median and P95 latency, success rate, and accuracy from deterministic checks with no LLM judge. Cost is tokens times the published price for input and output separately. A missing price shows as n/a, never $0. For this model Infero's list price is about 6% above DeepInfra's; I report that as it is." |
| 0:55–1:15 | Dashboard → Provider routing | "This is the observed provider for each of my requests, from the response header. Below it is what Infero publishes: the upstream cost per route, and 24-hour and 7-day success rates from `/status`. These are different measurements; neither guarantees the next route." |
| 1:15–1:30 | Dashboard → Failover (simulated) | "Failover is simulated locally and labelled that way: a 503 on the cheapest route falls back to the next, pinning with `allow_fallbacks: false` returns the error, and a 400 is never retried. Verifying it in production means observing over time, never breaking a real provider. Everything here runs offline, and CI tests it with mocks." |

## Trade-offs to mention if asked

- **Sequential requests** give clean latency numbers but say nothing about throughput under load.
- **Deterministic evaluation** is reproducible and free, but narrow.
- **Estimated vs billed cost:** the API exposes your balance, not a per-request charge.
- **The gateway margin vs failover and one bill:** the value is operational, not a cheaper token, for this model.
