"""Verified token prices and cost estimation.

Prices come from public, documented sources only:
  * Infero:    GET https://api.infero.xyz/v1/pricing        -> models[].price_in / price_out (USD per 1M tokens)
  * DeepInfra: GET https://api.deepinfra.com/v1/openai/models -> data[].metadata.pricing.input_tokens / output_tokens

If a price cannot be found we return None. A missing price is never treated as $0.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

INFERO_API = "https://api.infero.xyz"
DEEPINFRA_MODELS_URL = "https://api.deepinfra.com/v1/openai/models"
SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "results" / "demo" / "public_snapshot"

# public file name in the snapshot dir -> live URL
PUBLIC_SOURCES = {
    "models.json": f"{INFERO_API}/v1/models",
    "pricing.json": f"{INFERO_API}/v1/pricing",
    "pricing_history.json": f"{INFERO_API}/v1/pricing/history",
    "quality.json": f"{INFERO_API}/v1/quality",
    "status.json": f"{INFERO_API}/status",
    "deepinfra_models.json": DEEPINFRA_MODELS_URL,
}


@dataclass(frozen=True)
class Price:
    input_per_m: float  # USD per 1M input tokens
    output_per_m: float  # USD per 1M output tokens
    source: str  # URL (or snapshot path) the numbers came from
    fetched_at: str  # ISO timestamp of when they were read


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_public(name: str, offline: bool = False, timeout: float = 20.0) -> tuple[dict, str, str]:
    """Return (json, source, fetched_at) for one public source, live or from the saved snapshot."""
    if not offline:
        url = PUBLIC_SOURCES[name]
        r = httpx.get(url, timeout=timeout)
        r.raise_for_status()
        return r.json(), url, utc_now()
    path = SNAPSHOT_DIR / name
    captured = json.loads((SNAPSHOT_DIR / "_captured.json").read_text(encoding="utf-8"))["captured_at_utc"]
    return json.loads(path.read_text(encoding="utf-8")), f"snapshot:{path.name} (from {PUBLIC_SOURCES[name]})", captured


def save_snapshot() -> Path:
    """Refresh the offline snapshot from the live public endpoints (no API key needed)."""
    for name in PUBLIC_SOURCES:
        data, _, _ = load_public(name)
        (SNAPSHOT_DIR / name).write_text(json.dumps(data, indent=1), encoding="utf-8")
    (SNAPSHOT_DIR / "_captured.json").write_text(
        json.dumps({"captured_at_utc": utc_now(), "note": "Raw public endpoint responses for offline mode."}, indent=1),
        encoding="utf-8",
    )
    return SNAPSHOT_DIR


def infero_price(pricing_json: dict, model: str, source: str, fetched_at: str) -> Price | None:
    for m in pricing_json.get("models", []):
        if m.get("id") == model and m.get("price_in") is not None and m.get("price_out") is not None:
            return Price(float(m["price_in"]), float(m["price_out"]), source, fetched_at)
    return None


def deepinfra_price(models_json: dict, model: str, source: str, fetched_at: str) -> Price | None:
    for m in models_json.get("data", []):
        if m.get("id") == model:
            p = (m.get("metadata") or {}).get("pricing") or {}
            if p.get("input_tokens") is not None and p.get("output_tokens") is not None:
                return Price(
                    round(float(p["input_tokens"]), 6), round(float(p["output_tokens"]), 6), source, fetched_at
                )
    return None


def resolve_price(pricing_key: str, offline: bool = False) -> Price | None:
    """pricing_key is "infero:<model>" or "deepinfra:<model>". Anything else -> None (unknown)."""
    vendor, _, model = pricing_key.partition(":")
    try:
        if vendor == "infero":
            data, src, ts = load_public("pricing.json", offline)
            return infero_price(data, model, src, ts)
        if vendor == "deepinfra":
            data, src, ts = load_public("deepinfra_models.json", offline)
            return deepinfra_price(data, model, src, ts)
    except (httpx.HTTPError, OSError, ValueError, KeyError):
        return None
    return None


def estimate_cost(price: Price | None, input_tokens: int | None, output_tokens: int | None) -> float | None:
    """Input and output tokens are priced separately. Unknown price or usage -> None, never 0."""
    if price is None or input_tokens is None or output_tokens is None:
        return None
    return (input_tokens * price.input_per_m + output_tokens * price.output_per_m) / 1_000_000
