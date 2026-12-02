"""Provider routing explorer built only from Infero's documented public (no-key) endpoints.

Public metrics here are Infero's own published numbers. They are a different thing from what our
benchmark measures from this machine; the dashboard shows both side by side and labels them.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from benchmark.pricing import load_public

SOURCES = ["models.json", "pricing.json", "pricing_history.json", "quality.json", "status.json"]


def load_all(offline: bool = False) -> dict:
    out = {}
    for name in SOURCES:
        data, source, fetched_at = load_public(name, offline=offline)
        out[name.removesuffix(".json")] = {"data": data, "source": source, "fetched_at": fetched_at}
    return out


def models_table(pub: dict) -> pd.DataFrame:
    rows = [
        {
            "model": m.get("id"),
            "kind": m.get("kind"),
            "price_in_per_m": m.get("price_in"),
            "price_out_per_m": m.get("price_out"),
            "price_unit": m.get("price_unit"),
            "providers": ", ".join(m.get("providers") or []),
            "provider_count": len(m.get("providers") or []),
            "verified": m.get("verified"),
        }
        for m in pub["models"]["data"].get("data", [])
    ]
    return pd.DataFrame(rows)


def providers_for_model(pub: dict, model: str) -> pd.DataFrame:
    """One row per provider route for a model: Infero's disclosed upstream cost + published status + canaries."""
    pricing = next((m for m in pub["pricing"]["data"].get("models", []) if m.get("id") == model), None)
    routes = (pricing or {}).get("routes", [])
    status = pub["status"]["data"]
    quality = pub["quality"]["data"].get("results", {}).get(model, [])

    def route_status(window: str, provider: str) -> dict:
        for r in status.get(window, {}).get("routes", []):
            if r.get("model") == model and r.get("provider") == provider:
                return r
        return {}

    rows = []
    for r in routes:
        p = r.get("provider")
        s24, s7 = route_status("last_24h", p), route_status("last_7d", p)
        checks = {f"canary_{q['check']}": q.get("pass_rate") for q in quality if q.get("provider") == p}
        rows.append(
            {
                "provider": p,
                "upstream_cost_in_per_m": r.get("cost_in"),
                "upstream_cost_out_per_m": r.get("cost_out"),
                "success_rate_24h": s24.get("success_rate"),
                "avg_latency_ms_24h": s24.get("avg_latency_ms"),
                "requests_24h": (s24.get("ok") or 0) + (s24.get("fail") or 0) if s24 else None,
                "success_rate_7d": s7.get("success_rate"),
                "avg_latency_ms_7d": s7.get("avg_latency_ms"),
                **checks,
            }
        )
    return pd.DataFrame(rows)


def sticker_price(pub: dict, model: str) -> dict | None:
    m = next((m for m in pub["pricing"]["data"].get("models", []) if m.get("id") == model), None)
    if not m:
        return None
    return {k: m.get(k) for k in ("price_in", "price_out", "floor_in", "floor_out", "price_unit")}


def price_history(pub: dict, model: str) -> pd.DataFrame:
    rows = [h for h in pub["pricing_history"]["data"].get("history", []) if h.get("model") == model]
    df = pd.DataFrame(rows)
    if not df.empty:
        df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True)
    return df


def provider_overview(pub: dict) -> pd.DataFrame:
    rows = []
    for window in ("last_24h", "last_7d"):
        for p in pub["status"]["data"].get(window, {}).get("providers", []):
            rows.append({"window": window, **p})
    return pd.DataFrame(rows)


def status_generated_at(pub: dict) -> str | None:
    ts = pub["status"]["data"].get("generated_at")
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d %H:%M UTC") if ts else None
