"""Write results to disk (CSV, JSON, Markdown) and print them in the terminal."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

SYNTHETIC_BANNER = "SYNTHETIC DEMO DATA: generated offline from a seeded random model. These are NOT measurements."
LIMITATIONS = [
    "Small samples: with 5-100 prompts per target, P95 latency rests on very few data points.",
    "Latency is end-to-end from this machine (network + gateway + provider queue + generation). It varies by "
    "location, time of day and provider load.",
    "Cost is an estimate: reported token usage x published list prices. It is not the billed amount. Cached-token "
    "discounts, batch discounts, rebates and top-up fees are not modelled.",
    "Requests with an unknown price or missing token usage are excluded from cost totals (not counted as $0).",
    "Accuracy only covers the narrow, deterministic tasks in this dataset. It is not a measure of overall model "
    "quality.",
    "Automatic routing can pick a different provider for each request; the cheapest listed provider is not "
    "guaranteed to serve the next one.",
    "Requests run sequentially (concurrency 1), so throughput under load was not tested.",
]


def fmt(v, kind="num"):
    if v is None:
        return "n/a"
    if kind == "usd":
        return f"${v:.6f}"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "diff":
        return f"{v:+.1f}%"
    if kind == "ms":
        return f"{v:,.0f} ms"
    return str(v)


def write_results(records: list[dict], summary: dict, meta: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(out_dir / "requests.csv", index=False)
    (out_dir / "requests.json").write_text(json.dumps(records, indent=1, ensure_ascii=False), encoding="utf-8")
    full = {"meta": meta, "summary": summary, "limitations": LIMITATIONS}
    (out_dir / "summary.json").write_text(json.dumps(full, indent=1), encoding="utf-8")
    (out_dir / "report.md").write_text(markdown_report(summary, meta), encoding="utf-8")
    return out_dir


def markdown_report(summary: dict, meta: dict) -> str:
    lines = []
    if meta.get("synthetic"):
        lines += [f"> **{SYNTHETIC_BANNER}**", ""]
    lines += [
        f"# Benchmark report: {meta['run_id']}",
        "",
        f"- Mode: **{'synthetic demo' if meta.get('synthetic') else 'live'}**",
        f"- Started: {meta['started_at']}  |  Finished: {meta['finished_at']}",
        f"- Sample size: {meta['prompts']} prompts x {len(summary['targets'])} targets "
        f"(+{meta['warmup']} warm-up per target, excluded)",
        f"- Order: seeded interleaving (seed {meta['seed']}); concurrency 1; timeout {meta['timeout_s']}s; "
        f"retries {meta['retries']}",
        f"- Generation params: temperature {meta['temperature']}, max_tokens {meta['max_tokens']}",
        "",
        "## Pricing used",
        "",
        "| Target | Model | Input $/1M | Output $/1M | Source | Read at |",
        "|---|---|---|---|---|---|",
    ]
    for name, p in meta["prices"].items():
        model = meta["target_models"].get(name, "")
        if p:
            lines.append(
                f"| {name} | {model} | {p['input_per_m']} | {p['output_per_m']} | {p['source']} | {p['fetched_at']} |"
            )
        else:
            lines.append(f"| {name} | {model} | unknown | unknown | no verified price | - |")
    lines += [
        "",
        "## Results",
        "",
        "| Target | Success | Median | P95 | Mean | Accuracy | Est. cost total | Avg cost / success | Providers |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, s in summary["targets"].items():
        prov = ", ".join(f"{k}: {v}" for k, v in s["providers_seen"].items())
        lines.append(
            f"| {name} | {fmt(s['success_rate'], 'pct')} | {fmt(s['latency_median_ms'], 'ms')} | "
            f"{fmt(s['latency_p95_ms'], 'ms')} | {fmt(s['latency_mean_ms'], 'ms')} | {fmt(s['accuracy'], 'pct')} | "
            f"{fmt(s['total_estimated_cost_usd'], 'usd')} | {fmt(s['avg_cost_per_success_usd'], 'usd')} | {prov} |"
        )
    if summary["vs_baseline"]:
        lines += [
            "",
            f"## Compared with `{summary['baseline']}` (negative = lower than baseline)",
            "",
            "| Target | Cost / success | Median latency | P95 latency |",
            "|---|---|---|---|",
        ]
        for name, d in summary["vs_baseline"].items():
            lines.append(
                f"| {name} | {fmt(d['cost_per_success_pct'], 'diff')} | "
                f"{fmt(d['median_latency_pct'], 'diff')} | {fmt(d['p95_latency_pct'], 'diff')} |"
            )
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in LIMITATIONS] + [""]
    return "\n".join(lines)


def print_summary(summary: dict, meta: dict, console: Console | None = None) -> None:
    console = console or Console()
    if meta.get("synthetic"):
        console.print(Panel(SYNTHETIC_BANNER, style="bold yellow"))
    t = Table(title=f"Run {meta['run_id']} ({meta['prompts']} prompts per target)")
    for col in [
        "Target",
        "Success",
        "Median",
        "P95",
        "Accuracy",
        "Est. cost",
        "vs direct (cost)",
        "vs direct (median)",
    ]:
        t.add_column(col)
    for name, s in summary["targets"].items():
        d = summary["vs_baseline"].get(name, {})
        t.add_row(
            name,
            fmt(s["success_rate"], "pct"),
            fmt(s["latency_median_ms"], "ms"),
            fmt(s["latency_p95_ms"], "ms"),
            fmt(s["accuracy"], "pct"),
            fmt(s["total_estimated_cost_usd"], "usd"),
            fmt(d.get("cost_per_success_pct"), "diff"),
            fmt(d.get("median_latency_pct"), "diff"),
        )
    console.print(t)
