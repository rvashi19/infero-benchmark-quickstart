"""Benchmark orchestration: targets, a seeded interleaved plan, the cost preflight and the run loop."""

from __future__ import annotations

import json
import math
import os
import random
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from benchmark.client import INFERO_BASE_URL, CallResult, chat, make_client
from benchmark.evaluator import evaluate
from benchmark.models import PromptSpec, RequestRecord, Target
from benchmark.pricing import SNAPSHOT_DIR, Price, estimate_cost, resolve_price, utc_now

DATASET = Path(__file__).resolve().parent.parent / "datasets" / "benchmark_prompts.json"
SIZES = {"smoke": 5, "quick": 20, "full": 100}
HARD_MAX_TOKENS = 1024  # conservative ceiling regardless of CLI flags
RETRYABLE = {"rate_limit", "server_error", "timeout", "connection"}


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Settings:
    infero_model: str = "gpt-oss-120b"
    direct_model: str = "openai/gpt-oss-120b"
    direct_base_url: str = "https://api.deepinfra.com/v1/openai"
    pinned_provider: str = "deepinfra"
    max_budget_usd: float = 0.25
    max_tokens: int = 512
    temperature: float = 0.0
    timeout_s: float = 60.0
    retries: int = 0
    warmup: int = 1
    seed: int = 42
    targets: list[str] = field(default_factory=lambda: ["direct", "infero-auto", "infero-pinned"])

    @classmethod
    def from_env(cls) -> Settings:
        s = cls()
        s.infero_model = os.getenv("INFERO_MODEL") or s.infero_model
        s.direct_model = os.getenv("DIRECT_PROVIDER_MODEL") or s.direct_model
        s.direct_base_url = os.getenv("DIRECT_PROVIDER_BASE_URL") or s.direct_base_url
        s.pinned_provider = os.getenv("INFERO_PINNED_PROVIDER") or s.pinned_provider
        s.max_budget_usd = float(os.getenv("MAX_BENCHMARK_BUDGET_USD") or s.max_budget_usd)
        return s


def build_targets(s: Settings) -> list[Target]:
    direct_vendor = "deepinfra" if "deepinfra.com" in s.direct_base_url else "unknown"
    all_targets = {
        "direct": Target(
            name="direct",
            base_url=s.direct_base_url,
            model=s.direct_model,
            api_key_env="DIRECT_PROVIDER_API_KEY",
            pricing_key=f"{direct_vendor}:{s.direct_model}",
        ),
        "infero-auto": Target(
            name="infero-auto",
            base_url=INFERO_BASE_URL,
            model=s.infero_model,
            api_key_env="INFERO_API_KEY",
            pricing_key=f"infero:{s.infero_model}",
        ),
        "infero-pinned": Target(
            name="infero-pinned",
            base_url=INFERO_BASE_URL,
            model=s.infero_model,
            api_key_env="INFERO_API_KEY",
            # Documented routing control: only this provider, and do not fail over.
            extra_body={"provider": {"only": [s.pinned_provider], "allow_fallbacks": False}},
            pricing_key=f"infero:{s.infero_model}",
        ),
    }
    return [all_targets[n] for n in s.targets]


def load_prompts(path: Path = DATASET, limit: int | None = None) -> list[PromptSpec]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    items = raw["prompts"] if isinstance(raw, dict) else raw
    prompts = [PromptSpec.model_validate(p) for p in items]
    if not prompts:
        raise ValueError(f"dataset {path} contains no prompts")
    ids = [p.id for p in prompts]
    if len(ids) != len(set(ids)):
        raise ValueError("dataset prompt ids must be unique")
    if limit is not None:
        # Take an even spread across categories so a 5-prompt smoke test still covers several.
        by_cat: dict[str, list[PromptSpec]] = {}
        for p in prompts:
            by_cat.setdefault(p.category, []).append(p)
        picked: list[PromptSpec] = []
        while len(picked) < min(limit, len(prompts)):
            for cat in sorted(by_cat):
                if by_cat[cat] and len(picked) < limit:
                    picked.append(by_cat[cat].pop(0))
        prompts = picked
    return prompts


def build_plan(prompts: list[PromptSpec], targets: list[Target], seed: int) -> list[tuple[PromptSpec, Target]]:
    """Shuffle prompt order, then shuffle target order per prompt. Every target sees every prompt,
    close together in time, so network/provider drift affects all targets roughly equally."""
    rng = random.Random(seed)
    order = prompts[:]
    rng.shuffle(order)
    plan = []
    for p in order:
        ts = targets[:]
        rng.shuffle(ts)
        plan.extend((p, t) for t in ts)
    return plan


def estimate_input_tokens(text: str) -> int:
    # Deliberately pessimistic (about 3 chars/token + chat template overhead) so the preflight is an upper bound.
    return math.ceil(len(text) / 3) + 30


@dataclass
class Preflight:
    requests: int
    max_cost_usd: float | None  # None when a target has no verified price
    unpriced_targets: list[str]
    prices: dict[str, Price | None]


def preflight(plan, targets: list[Target], s: Settings, offline: bool = False) -> Preflight:
    prices = {t.name: resolve_price(t.pricing_key, offline=offline) for t in targets}
    total = 0.0
    unpriced = [n for n, p in prices.items() if p is None]
    for p, t in plan:
        cost = estimate_cost(prices[t.name], estimate_input_tokens(p.prompt), s.max_tokens)
        total += cost or 0.0
    warm = s.warmup * len(targets)
    for t in targets:  # warm-up requests cost money too
        total += (estimate_cost(prices[t.name], 40, s.max_tokens) or 0.0) * s.warmup
    return Preflight(len(plan) + warm, None if unpriced else total, unpriced, prices)


def check_budget(pf: Preflight, s: Settings, accept_unpriced: bool = False) -> None:
    if pf.unpriced_targets and not accept_unpriced:
        raise BudgetExceeded(
            f"No verified price for {pf.unpriced_targets}; cannot bound the cost. "
            "Use a priced provider or pass --accept-unpriced."
        )
    if pf.max_cost_usd is not None and pf.max_cost_usd > s.max_budget_usd:
        raise BudgetExceeded(
            f"Worst-case estimate ${pf.max_cost_usd:.4f} exceeds MAX_BENCHMARK_BUDGET_USD=${s.max_budget_usd:.2f}."
        )


class SyntheticBackend:
    """Offline demo responses. Every value is generated from a seeded RNG and is NOT a measurement.
    Latency centres come from the saved public /status snapshot so the shapes look plausible."""

    def __init__(self, s: Settings, seed: int):
        self.s, self.seed = s, seed
        status = json.loads((SNAPSHOT_DIR / "status.json").read_text(encoding="utf-8"))
        self.route_latency = {
            (r["provider"], r["model"]): r["avg_latency_ms"] for r in status.get("last_24h", {}).get("routes", [])
        }
        models = json.loads((SNAPSHOT_DIR / "models.json").read_text(encoding="utf-8"))
        self.providers = next((m["providers"] for m in models["data"] if m["id"] == s.infero_model), ["deepinfra"])

    def __call__(self, target: Target, spec: PromptSpec) -> CallResult:
        rng = random.Random(f"{self.seed}|{target.name}|{spec.id}")
        if target.name == "direct":
            provider = "deepinfra"
        elif target.name == "infero-pinned":
            provider = self.s.pinned_provider
        else:
            provider = rng.choices(self.providers, weights=[max(1, 6 - 3 * i) for i in range(len(self.providers))])[0]
        base = self.route_latency.get((provider, self.s.infero_model), 900.0)
        if target.name != "direct":
            base += 40  # synthetic gateway hop
        latency = base * rng.lognormvariate(0, 0.35)
        if rng.random() < 0.02:
            return CallResult(
                False,
                http_status=503,
                latency_ms=latency,
                provider=provider,
                error_category="server_error",
                error_detail="SYNTHETIC upstream 503",
            )
        text = spec.reference if rng.random() < 0.9 else "I am not sure."
        tin, tout = estimate_input_tokens(spec.prompt) - 10, 60 + rng.randint(0, 120)  # includes reasoning tokens
        return CallResult(
            True,
            http_status=200,
            latency_ms=latency,
            provider=provider,
            request_id=f"synthetic-{uuid.UUID(int=rng.getrandbits(128))}",
            text=text,
            input_tokens=tin,
            output_tokens=tout,
            total_tokens=tin + tout,
        )


def _call_with_retries(fn, retries: int) -> tuple[CallResult, int]:
    attempt = 0
    while True:
        attempt += 1
        result = fn()
        if result.success or result.error_category not in RETRYABLE or attempt > retries:
            return result, attempt
        time.sleep(min(2**attempt, 8))


def run(
    plan,
    targets: list[Target],
    s: Settings,
    prices: dict[str, Price | None],
    *,
    synthetic: bool,
    on_record=None,
) -> list[RequestRecord]:
    run_id = time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + ("-demo" if synthetic else "-live")
    max_tokens = min(s.max_tokens, HARD_MAX_TOKENS)
    backend = SyntheticBackend(s, s.seed) if synthetic else None
    clients = {}
    if not synthetic:
        for t in targets:
            key = os.getenv(t.api_key_env)
            if not key:
                raise RuntimeError(f"{t.api_key_env} is not set (needed for target {t.name!r}).")
            clients[t.name] = make_client(t.base_url, key, timeout=s.timeout_s)

    def call(t: Target, spec: PromptSpec) -> tuple[CallResult, int]:
        if synthetic:
            return backend(t, spec), 1
        idem = str(uuid.uuid4())  # same key across retries => billing-safe on Infero
        return _call_with_retries(
            lambda: chat(
                clients[t.name],
                t.model,
                spec.prompt,
                max_tokens=max_tokens,
                temperature=s.temperature,
                extra_body=t.extra_body,
                idempotency_key=idem,
            ),
            s.retries,
        )

    records: list[RequestRecord] = []
    warm_spec = PromptSpec(
        id="warmup",
        category="warmup",
        prompt="Reply with the word ok.",
        method="normalized",
        expected="ok",
        reference="ok",
    )
    jobs = [(warm_spec, t, True) for t in targets for _ in range(s.warmup)] + [(p, t, False) for p, t in plan]
    for spec, t, is_warm in jobs:
        res, attempts = call(t, spec)
        correct, detail = evaluate(spec, res.text) if res.success else (None, None)
        provider = res.provider or ("deepinfra" if t.name == "direct" and "deepinfra" in t.base_url else None)
        rec = RequestRecord(
            run_id=run_id,
            synthetic=synthetic,
            warmup=is_warm,
            timestamp=utc_now(),
            target=t.name,
            endpoint=t.base_url + "/chat/completions",
            model=t.model,
            prompt_id=spec.id,
            category=spec.category,
            request_id=res.request_id,
            provider=provider,
            http_status=res.http_status,
            latency_ms=res.latency_ms,
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            total_tokens=res.total_tokens,
            cached_tokens=res.cached_tokens,
            estimated_cost_usd=estimate_cost(prices.get(t.name), res.input_tokens, res.output_tokens),
            balance_usd_after=res.balance_usd,
            attempts=attempts,
            success=res.success,
            error_category=res.error_category,
            error_detail=res.error_detail,
            response_text=res.text,
            correct=correct,
            eval_detail=detail,
        )
        records.append(rec)
        if on_record:
            on_record(rec)
    return records
