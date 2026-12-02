"""Summary statistics. Kept explicit (no hidden library defaults) so every number is explainable."""

from __future__ import annotations

import math
import statistics

import pandas as pd


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolation percentile (same as numpy's default). q in [0, 100]."""
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    rank = (q / 100) * (len(xs) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    return xs[lo] + (xs[hi] - xs[lo]) * (rank - lo)


def pct_diff(value: float | None, baseline: float | None) -> float | None:
    """(value - baseline) / baseline * 100. Negative = lower than baseline."""
    if value is None or baseline in (None, 0):
        return None
    return (value - baseline) / baseline * 100


def summarize_target(df: pd.DataFrame) -> dict:
    n = len(df)
    ok = df[df["success"]]
    lat = ok["latency_ms"].dropna().tolist()  # latency of successful requests only
    priced = ok["estimated_cost_usd"].notna()
    cost_known = ok.loc[priced, "estimated_cost_usd"]
    graded = ok["correct"].dropna()
    return {
        "requests": n,
        "successes": len(ok),
        "success_rate": len(ok) / n if n else None,
        "error_rate": (n - len(ok)) / n if n else None,
        "errors_by_category": df.loc[~df["success"], "error_category"].value_counts().to_dict(),
        "latency_mean_ms": statistics.fmean(lat) if lat else None,
        "latency_median_ms": statistics.median(lat) if lat else None,
        "latency_p95_ms": percentile(lat, 95),
        "input_tokens": int(ok["input_tokens"].sum()) if len(ok) else 0,
        "output_tokens": int(ok["output_tokens"].sum()) if len(ok) else 0,
        "total_estimated_cost_usd": float(cost_known.sum()) if len(cost_known) else None,
        "requests_without_cost": int((~priced).sum()),  # unknown price or missing usage: excluded, NOT zero
        "avg_cost_per_success_usd": float(cost_known.mean()) if len(cost_known) else None,
        "accuracy": float(graded.mean()) if len(graded) else None,
        "providers_seen": df["provider"].fillna("unknown").value_counts().to_dict(),
    }


def summarize(records: list[dict], baseline: str = "direct") -> dict:
    """Per-target summary plus % differences against the baseline target. Warm-ups are excluded."""
    if not records:
        raise ValueError("no records to summarize")
    df = pd.DataFrame(records)
    df = df[~df["warmup"]]
    out = {"targets": {}, "vs_baseline": {}, "baseline": baseline}
    for name, group in df.groupby("target", sort=False):
        out["targets"][name] = summarize_target(group)
    base = out["targets"].get(baseline)
    if base:
        for name, s in out["targets"].items():
            if name == baseline:
                continue
            out["vs_baseline"][name] = {
                "cost_per_success_pct": pct_diff(s["avg_cost_per_success_usd"], base["avg_cost_per_success_usd"]),
                "median_latency_pct": pct_diff(s["latency_median_ms"], base["latency_median_ms"]),
                "p95_latency_pct": pct_diff(s["latency_p95_ms"], base["latency_p95_ms"]),
            }
    return out


def accuracy_by_category(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records)
    df = df[(~df["warmup"]) & df["correct"].notna()]
    if df.empty:
        return pd.DataFrame(columns=["category", "target", "accuracy"])
    df["correct"] = df["correct"].astype(float)
    return df.groupby(["category", "target"])["correct"].mean().reset_index(name="accuracy")
