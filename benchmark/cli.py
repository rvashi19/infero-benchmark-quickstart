"""Command line entry point:  python -m benchmark.cli <command>

Commands
  run        benchmark (default: offline --demo smoke test; live runs need --live and approval)
  explore    provider routing explorer from Infero's public endpoints
  failover   SIMULATED failover scenarios
  snapshot   refresh the offline copy of the public endpoints
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from benchmark import routing
from benchmark.failover import demo_scenarios
from benchmark.metrics import summarize
from benchmark.pricing import save_snapshot, utc_now
from benchmark.reporting import print_summary, write_results
from benchmark.runner import (
    DATASET,
    SIZES,
    BudgetExceeded,
    Settings,
    build_plan,
    build_targets,
    check_budget,
    load_prompts,
    preflight,
    run,
)

RESULTS = Path(__file__).resolve().parent.parent / "results"
console = Console()


def cmd_run(a) -> int:
    s = Settings.from_env()
    s.seed, s.retries, s.warmup, s.max_tokens, s.timeout_s = a.seed, a.retries, a.warmup, a.max_tokens, a.timeout
    if a.targets:
        s.targets = a.targets.split(",")
    synthetic = not a.live
    limit = SIZES.get(a.size) if a.size in SIZES else int(a.size)
    prompts = load_prompts(Path(a.dataset), limit=limit)
    targets = build_targets(s)
    plan = build_plan(prompts, targets, s.seed)
    pf = preflight(plan, targets, s, offline=synthetic)

    console.print(f"[bold]{'SYNTHETIC DEMO (offline, no API calls)' if synthetic else 'LIVE benchmark'}[/]")
    console.print(f"{len(prompts)} prompts x {len(targets)} targets + {s.warmup} warm-up each = {pf.requests} requests")
    for name, p in pf.prices.items():
        console.print(
            f"  {name:14} "
            + (f"${p.input_per_m}/1M in, ${p.output_per_m}/1M out  ({p.source})" if p else "[red]no verified price[/]")
        )
    if not synthetic:
        cost = "unknown" if pf.max_cost_usd is None else f"${pf.max_cost_usd:.4f}"
        console.print(
            f"Worst-case cost estimate: [bold]{cost}[/] (budget ${s.max_budget_usd:.2f}, max_tokens {s.max_tokens})"
        )
        try:
            check_budget(pf, s, accept_unpriced=a.accept_unpriced)
        except BudgetExceeded as e:
            console.print(f"[red]Refusing to run:[/] {e}")
            return 2
        if not a.yes and input("This makes billable API calls. Type 'yes' to continue: ").strip().lower() != "yes":
            console.print("Cancelled. Nothing was sent.")
            return 1

    started = utc_now()
    try:
        records = run(
            plan,
            targets,
            s,
            pf.prices,
            synthetic=synthetic,
            on_record=lambda r: console.print(
                f"  {r.target:14} {r.prompt_id:10} {'ok ' if r.success else 'ERR'} "
                f"{(r.latency_ms or 0):7.0f} ms  {r.provider or '-':10} "
                f"{'' if r.correct is None else ('correct' if r.correct else 'wrong')}"
                f"{(' ' + (r.error_category or '')) if not r.success else ''}",
                highlight=False,
            ),
        )
    except RuntimeError as e:
        console.print(f"[red]{e}[/] See .env.example.")
        return 2
    rows = [r.model_dump() for r in records]
    summary = summarize(rows, baseline="direct")
    meta = {
        "run_id": records[0].run_id,
        "synthetic": synthetic,
        "started_at": started,
        "finished_at": utc_now(),
        "prompts": len(prompts),
        "warmup": s.warmup,
        "seed": s.seed,
        "timeout_s": s.timeout_s,
        "retries": s.retries,
        "temperature": s.temperature,
        "max_tokens": s.max_tokens,
        "dataset": str(a.dataset),
        "target_models": {t.name: t.model for t in targets},
        "target_routing": {t.name: t.extra_body for t in targets},
        "prices": {k: (asdict(v) if v else None) for k, v in pf.prices.items()},
    }
    out = Path(a.out) if a.out else RESULTS / ("demo" if synthetic else "live") / meta["run_id"]
    write_results(rows, summary, meta, out)
    print_summary(summary, meta, console)
    console.print(f"Saved to {out}")
    return 0


def cmd_explore(a) -> int:
    pub = routing.load_all(offline=a.offline)
    src = "saved snapshot" if a.offline else "live public endpoints"
    console.print(
        f"[bold]Infero provider routing explorer[/] ({src}; status generated {routing.status_generated_at(pub)})"
    )
    if not a.model:
        df = routing.models_table(pub)
        df = df[df["kind"] == "chat"].sort_values("provider_count", ascending=False).head(a.top)
        t = Table(title=f"Chat models with the most provider routes (top {a.top})")
        for c in ["model", "price_in_per_m", "price_out_per_m", "providers"]:
            t.add_column(c)
        for _, r in df.iterrows():
            t.add_row(r["model"], str(r["price_in_per_m"]), str(r["price_out_per_m"]), r["providers"])
        console.print(t)
        console.print("Pick one with:  python -m benchmark.cli explore --model gpt-oss-120b")
        return 0
    sticker = routing.sticker_price(pub, a.model)
    if not sticker:
        console.print(f"[red]Model {a.model!r} not found in /v1/pricing.[/]")
        return 1
    console.print(f"Infero price for {a.model}: ${sticker['price_in']}/1M in, ${sticker['price_out']}/1M out")
    df = routing.providers_for_model(pub, a.model)
    t = Table(title="Provider routes (published by Infero, not measured by us)")
    for c in df.columns:
        t.add_column(c)
    for _, r in df.iterrows():
        t.add_row(
            *[
                "n/a"
                if v is None or v != v
                else (
                    f"{v:g}"
                    if isinstance(v, float) and v.is_integer()
                    else f"{v:.3f}"
                    if isinstance(v, float)
                    else str(v)
                )
                for v in r
            ]
        )
    console.print(t)
    console.print(
        "[dim]upstream_cost = what Infero discloses it pays each provider. You pay the Infero price above.\n"
        "Automatic routing prefers the cheapest healthy route, but no route is guaranteed for the next "
        "request; read x-infero-provider on each response to see who served it.[/]"
    )
    return 0


def cmd_failover(a) -> int:
    console.print(
        "[bold yellow]SIMULATED failover. Local, in-process, no real providers. "
        "This does not test Infero's production infrastructure.[/]"
    )
    for name, (status, journey) in demo_scenarios().items():
        path = "  ->  ".join(f"{s.provider} [{s.status} {s.outcome}]" for s in journey)
        console.print(f"\n[bold]{name}[/]\n  {path}\n  final status: {status}")
    return 0


def cmd_snapshot(a) -> int:
    console.print(f"Saved public endpoint snapshot to {save_snapshot()}")
    return 0


def main(argv=None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(
        prog="python -m benchmark.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a benchmark")
    r.add_argument("--size", default="smoke", help="smoke (5), quick (20), full (100), or a number")
    r.add_argument("--dataset", default=str(DATASET))
    r.add_argument("--live", action="store_true", help="send real (billable) requests; default is offline demo")
    r.add_argument("--yes", action="store_true", help="skip the interactive approval prompt for live runs")
    r.add_argument("--accept-unpriced", action="store_true", help="allow targets without a verified price")
    r.add_argument("--targets", help="comma list from: direct,infero-auto,infero-pinned")
    r.add_argument("--seed", type=int, default=42)
    r.add_argument("--retries", type=int, default=0)
    r.add_argument("--warmup", type=int, default=1)
    r.add_argument("--max-tokens", type=int, default=512)
    r.add_argument("--timeout", type=float, default=60.0)
    r.add_argument("--out", help="output directory")
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("explore", help="provider routing explorer")
    e.add_argument("--model")
    e.add_argument("--offline", action="store_true", help="use the saved snapshot instead of live endpoints")
    e.add_argument("--top", type=int, default=15)
    e.set_defaults(fn=cmd_explore)
    sub.add_parser("failover", help="SIMULATED failover scenarios").set_defaults(fn=cmd_failover)
    sub.add_parser("snapshot", help="refresh offline public data").set_defaults(fn=cmd_snapshot)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
