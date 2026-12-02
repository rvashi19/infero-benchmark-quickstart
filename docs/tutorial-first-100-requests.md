# Your First 100 Requests with Infero: What Did You Actually Save?

*A practical tutorial. About 20 minutes, and less than $0.03 of API credit at the time of writing.*

> Community tutorial, not official Infero documentation. No benchmark results are given in this tutorial: you produce them yourself. Any number quoted here is a published list price, with its source.

## What you'll build

You'll send 100 identical prompts down three paths and compare the results:

```mermaid
flowchart LR
    B[benchmark runner] --> D[DeepInfra direct<br/>openai/gpt-oss-120b]
    B --> A[Infero auto routing<br/>gpt-oss-120b]
    B --> P[Infero pinned to DeepInfra<br/>gpt-oss-120b]
```

## Step 1: Set up (3 minutes)

```bash
git clone <repo-url> && cd infero-benchmark-quickstart
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # Windows: copy .env.example .env
```

Fill in `INFERO_API_KEY`, which you create at [console.infero.xyz](https://console.infero.xyz/login), and `DIRECT_PROVIDER_API_KEY`, a DeepInfra key.

## Step 2: Make one request (2 minutes)

The whole migration is the client constructor:

```python
client = OpenAI(base_url="https://api.infero.xyz/v1", api_key=os.environ["INFERO_API_KEY"])
```

```bash
python examples/quickstart.py
```

Look at the `served by:` line. It comes from the `x-infero-provider` response header, which you can read only through the SDK's raw-response interface:

```python
raw = client.chat.completions.with_raw_response.create(model="gpt-oss-120b", messages=[...])
completion = raw.parse()
provider = raw.headers.get("x-infero-provider")
```

## Step 3: Read the price list before you measure anything (2 minutes)

```bash
python -m benchmark.cli explore --model gpt-oss-120b
```

You'll see Infero's price and every route behind it. When this tutorial was written (2026-12-02), the Infero price was $0.039 input / $0.18 output per 1M tokens. DeepInfra's own list price was $0.037 / $0.17. That's a margin of about 6% on Infero's side, consistent with its published formula "sticker = cheapest provider floor × 1.06".

This is the first lesson: **for a single model that the cheapest provider also sells directly, the gateway costs slightly more per token.** The benchmark tells you how that list price turns into real spending with real token counts, and what you get in exchange.

## Step 4: Rehearse offline (1 minute)

```bash
python -m benchmark.cli run --size smoke
```

The output is labelled **SYNTHETIC**. Use it to check that the pipeline works on your machine. Ignore the numbers.

## Step 5: Run the real thing (5–10 minutes)

```bash
python -m benchmark.cli run --live --size full
```

1. The CLI prints the prices it will use, with their source URLs.
2. It prints a worst-case cost (about $0.03 for 303 requests at the prices above) and compares it with `MAX_BENCHMARK_BUDGET_USD`.
3. Type `yes` to start.
4. Each request prints as it completes: target, prompt id, latency, provider, and whether the answer was correct.

## Step 6: Read your results

```bash
streamlit run dashboard/app.py
```

Choose your `results/live/...` run in the sidebar. Questions to ask:

**Cost.** Look at *Overview → Cost per success vs direct*. It is driven by two things: the per-token price difference, and differences in token counts. Reasoning models can produce different amounts of reasoning on different providers. If output token counts differ noticeably between `direct` and `infero-pinned`, which use the same provider, look into it before drawing conclusions.

**Latency.** Compare `direct` with `infero-pinned` for the cost of the extra hop through the gateway. Compare `infero-pinned` with `infero-auto` for the effect of routing. Use the median for the typical request and P95 for the slow tail. A difference smaller than the spread you see in the box plot is noise.

**Reliability.** With 100 requests, one failure is 1 percentage point. Read the error categories in the *Request inspector*: a 429 means something different from a 503.

**Routing.** *Provider routing → Observed* shows who served your `infero-auto` requests. Compare it with the published `/status` table below it. They answer different questions: "what happened to my requests" versus "what Infero measured across its traffic".

**Accuracy.** Expect similar accuracy across the three paths, since it's the same model weights. A large gap is a signal to inspect individual responses, not proof of a quality difference.

### Example: what one real run looked like

The author's run on 2026-12-02 compared Infero only: the DeepInfra account had no credit, so every direct request returned HTTP 402. Your numbers will differ.

| | Infero auto | Infero pinned |
|---|---|---|
| Success | 100/100 | 100/100 |
| Median / P95 | 2,159 / 4,581 ms | 2,159 / 4,533 ms |
| Accuracy | 98% | 98% |
| Served by | deepinfra × 100 | deepinfra × 100 |

Some lessons from it:

- When auto routing always picks the same provider, auto vs pinned tells you little about routing.
- A failed target (402 here) is reported, not hidden.
- Two of the "wrong" answers were reasonable answers that a strict rule rejected ("room 7a" vs "7A"). Read the *Request inspector* before trusting an accuracy number.

Full report: [`results/live/20261202-011336-live/report.md`](../results/live/20261202-011336-live/report.md).

## Step 7: Decide

Write one sentence for your team, using your own numbers:

> "Through Infero, `gpt-oss-120b` cost X% more/less per successful request than DeepInfra direct, added Y ms median latency, and served Z% of requests through DeepInfra. We gain failover across N providers and one bill."

Then check whether that trade fits your workload, using the table in the [README](../README.md#8-does-infero-fit-your-workload).

## Limitations

See [limitations.md](limitations.md). In short: the samples are small, the network is yours, costs are estimates rather than bills, and the accuracy checks are narrow.

## Troubleshooting

See [troubleshooting.md](troubleshooting.md). The most common problems are a wrong model id (404), a missing key, and `empty_response` when `max_tokens` is too low for a reasoning model.

## Next steps

- Benchmark your own prompts: `--dataset my_prompts.json`.
- Try a model where Infero has several cheaper routes: `python -m benchmark.cli explore`, then set `INFERO_MODEL`. You'll also need to find the matching direct-provider model id.
- Read [What Happens When Your LLM Provider Goes Down?](failover-tutorial.md).
