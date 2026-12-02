# Getting started

## Requirements

- Python 3.11 or newer
- Windows, macOS or Linux
- No API key for the offline demo, the routing explorer or the dashboard

## Install

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell: .venv\Scripts\Activate.ps1)
source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
```

## Try everything offline

```bash
python -m benchmark.cli run                         # SYNTHETIC smoke run (5 prompts)
python -m benchmark.cli explore --offline           # routing explorer from the saved public snapshot
python -m benchmark.cli failover                    # SIMULATED failover scenarios
streamlit run dashboard/app.py                      # open http://localhost:8501
pytest                                              # mocked test suite
```

## Configure keys for live runs

```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

| Variable | Needed for | Default |
|---|---|---|
| `INFERO_API_KEY` | `infero-auto`, `infero-pinned`, examples | — |
| `INFERO_MODEL` | Infero model id | `gpt-oss-120b` |
| `INFERO_PINNED_PROVIDER` | provider for `infero-pinned` | `deepinfra` |
| `DIRECT_PROVIDER_API_KEY` | `direct` target | — |
| `DIRECT_PROVIDER_BASE_URL` | `direct` target | `https://api.deepinfra.com/v1/openai` |
| `DIRECT_PROVIDER_MODEL` | `direct` model id | `openai/gpt-oss-120b` |
| `MAX_BENCHMARK_BUDGET_USD` | live budget guard | `0.25` |

If you only have an Infero key, compare routing modes alone:

```bash
python -m benchmark.cli run --live --targets infero-auto,infero-pinned
```

## First live request

```bash
python examples/quickstart.py
python examples/provider_routing.py
```

## Live smoke benchmark

```bash
python -m benchmark.cli run --live
```

The CLI shows its prices and a worst-case cost, checks your budget, and waits for you to type `yes`. Results go to `results/live/<run_id>/`, which is git-ignored. Commit a live run only on purpose.

## Useful flags

| Flag | Meaning |
|---|---|
| `--size smoke\|quick\|full\|N` | 5, 20, 100 or N prompts per target |
| `--dataset FILE` | your own prompt file |
| `--targets a,b` | a subset of `direct,infero-auto,infero-pinned` |
| `--seed N` | changes the shuffled request order |
| `--retries N` | retry 429/5xx/timeout/connection errors (default 0) |
| `--warmup N` | warm-up requests per target, excluded from the stats (default 1) |
| `--max-tokens N` | output cap (hard ceiling 1024) |
| `--yes` | skip the typed approval (useful in scripts; the budget check still runs) |
