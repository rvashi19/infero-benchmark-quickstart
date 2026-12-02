# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: benchmark` | Running from the wrong folder | Run commands from the repository root |
| `INFERO_API_KEY is not set` | No `.env` file, or an empty value | Copy `.env.example` to `.env` and fill it in; check for spaces around `=` |
| `error_category = auth` (401) | Invalid key, or an Infero key sent to DeepInfra (or the reverse) | Each target reads its own variable; check both |
| `insufficient_balance` (402) | Infero prepaid credit is used up | Top up at console.infero.xyz |
| `not_found` (404) | Wrong model id | Infero ids come from `/v1/models`; DeepInfra uses `openai/gpt-oss-120b` |
| `rate_limit` (429) | Too many requests | Wait, then use `--retries 2`; the runner backs off between attempts |
| `server_error` (5xx) | Upstream or gateway failure | Rerun later; compare with `/status` for the same window |
| `timeout` | No response within 60 s | `--timeout 120`; check your network |
| `connection` | DNS, proxy or firewall problem | Check `curl https://api.infero.xyz/v1/models` |
| `empty_response` | A reasoning model used its whole token budget on reasoning | Raise `--max-tokens` (maximum 1024) |
| `malformed_response` | The body wasn't a valid chat completion | Look at `error_detail` in `requests.csv`; report it with the `request_id` |
| `provider` is empty for Infero | The `x-infero-provider` header was missing | Recorded as unknown. Not counted as a failure |
| `Refusing to run ... exceeds` | Worst-case cost is above your budget | Smaller `--size`, smaller `--max-tokens`, or raise `MAX_BENCHMARK_BUDGET_USD` deliberately |
| `No verified price` | The direct provider isn't DeepInfra | `--accept-unpriced` (cost shows n/a), or add a price source to `benchmark/pricing.py` |
| Dashboard says "No results yet" | No run directory exists | `python -m benchmark.cli run` |
| Dashboard live routing toggle errors | Offline, or behind a proxy | It falls back to the saved snapshot automatically |
| Unicode prompts look garbled in the Windows console | Legacy console code page | Use Windows Terminal, or set `PYTHONIOENCODING=utf-8`; saved files are always UTF-8 |
| `streamlit: command not found` | The virtual environment isn't active | Activate `.venv`, or run `python -m streamlit run dashboard/app.py` |
