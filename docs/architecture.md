# Architecture

The project is a small Python package, `benchmark/`, with three front ends: the CLI, the dashboard and the examples. There is no database or server; results are files.

```mermaid
flowchart TB
    CLI[benchmark/cli.py] --> Runner[runner.py<br/>targets, plan, preflight, run loop]
    Runner --> Client[client.py<br/>OpenAI SDK + raw headers]
    Runner --> Eval[evaluator.py<br/>deterministic checks]
    Runner --> Pricing[pricing.py<br/>verified prices, cost]
    Runner --> Synthetic[SyntheticBackend<br/>offline demo]
    CLI --> Metrics[metrics.py] --> Reporting[reporting.py<br/>CSV, JSON, Markdown, Rich]
    CLI --> Routing[routing.py<br/>public endpoints]
    CLI --> Failover[failover.py<br/>SIMULATED]
    Client -->|HTTPS| Infero[(api.infero.xyz)]
    Client -->|HTTPS| Direct[(api.deepinfra.com)]
    Pricing -->|no key| Public[(public endpoints<br/>or saved snapshot)]
    Routing --> Public
    Reporting --> Files[(results/…)]
    Dash[dashboard/app.py] --> Files
    Dash --> Routing
    Dash --> Failover
```

## Request flow (live run)

1. `cli.cmd_run` loads settings from `.env`, the dataset and the targets.
2. `runner.build_plan` creates the seeded, interleaved list of (prompt, target) pairs.
3. `runner.preflight` resolves a price for each target and computes the worst-case cost. `check_budget` enforces the budget, and the CLI waits for you to type `yes`.
4. `runner.run` sends the warm-ups, then each request through `client.chat`, which:
   - calls `client.chat.completions.with_raw_response.create(...)`;
   - reads `x-infero-provider` and `x-infero-balance-usd` from the headers;
   - parses the completion and reads `usage`;
   - turns every SDK exception into an `error_category`, never raising.
5. `evaluator.evaluate` grades the text, and `pricing.estimate_cost` prices the tokens.
6. `metrics.summarize` aggregates per target. `reporting.write_results` writes the files and `print_summary` prints the table.

## Modules

| File | Responsibility | Key functions |
|---|---|---|
| `models.py` | Pydantic shapes | `PromptSpec`, `Target`, `RequestRecord` |
| `client.py` | One measured API call | `make_client`, `chat`, `categorize_status`, `provider_from_headers` |
| `pricing.py` | Public data and prices | `load_public`, `resolve_price`, `estimate_cost`, `save_snapshot` |
| `evaluator.py` | Answer checking | `evaluate`, `clean`, `normalize` |
| `runner.py` | Orchestration and safety | `build_targets`, `build_plan`, `preflight`, `check_budget`, `run`, `SyntheticBackend` |
| `metrics.py` | Statistics | `percentile`, `pct_diff`, `summarize`, `accuracy_by_category` |
| `reporting.py` | Output | `write_results`, `markdown_report`, `print_summary` |
| `routing.py` | Routing explorer | `models_table`, `providers_for_model`, `price_history` |
| `failover.py` | Failover simulation | `route`, `demo_scenarios` |
| `cli.py` | Entry point | `run`, `explore`, `failover`, `snapshot` |

## Design decisions

| Decision | Alternative | Why this one |
|---|---|---|
| OpenAI SDK | Raw `httpx` calls | It is what customers use; it shows the migration really is a base-URL change |
| `with_raw_response` | A custom HTTP hook | The documented SDK way to read headers |
| Sequential requests | asyncio concurrency | Simpler, avoids self-inflicted 429s, and makes per-request latency cleaner. Throughput is out of scope |
| Files, not a database | SQLite | Results are small; CSV and JSON open anywhere |
| Synthetic backend in the runner | A separate mock server | The same code path from plan to report runs offline |
| Simulated failover in-process | Docker plus a fake gateway | Teaches the concepts with zero setup; clearly labelled |
| Deterministic evaluators | LLM-as-judge | Reproducible, free, and transparent |
