"""SIMULATED provider failover. Runs entirely in-process; no network, no real provider involved.

This models the *documented* request controls (`provider.only`, `provider.allow_fallbacks`) so you can
reason about them. It does NOT reproduce or verify Infero's production routing logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


@dataclass
class SimProvider:
    name: str
    cost_in: float  # USD per 1M tokens (illustrative)
    script: list[int] = field(default_factory=list)  # status codes to return, in order; then 200 forever
    latency_ms: float = 500.0
    calls: int = 0

    def handle(self) -> int:
        status = self.script[self.calls] if self.calls < len(self.script) else 200
        self.calls += 1
        return status


@dataclass
class Step:
    provider: str
    status: int
    latency_ms: float
    outcome: str  # "success", "failed: retryable", "failed: not retryable", "timeout"


def route(
    providers: list[SimProvider],
    *,
    only: list[str] | None = None,
    allow_fallbacks: bool = True,
    timeout_ms: float = 10_000,
) -> tuple[int, list[Step]]:
    """Try the cheapest eligible provider first; on a retryable failure, move to the next one
    if fallbacks are allowed. Returns (final_status, journey)."""
    eligible = sorted((p for p in providers if not only or p.name in only), key=lambda p: p.cost_in)
    if not eligible:
        return 404, []
    journey: list[Step] = []
    for p in eligible:
        status = p.handle()
        if p.latency_ms > timeout_ms:
            journey.append(Step(p.name, 504, timeout_ms, "timeout"))
            status = 504
        elif status == 200:
            journey.append(Step(p.name, 200, p.latency_ms, "success"))
            return 200, journey
        else:
            retryable = status in RETRYABLE_STATUS
            journey.append(
                Step(p.name, status, p.latency_ms, f"failed: {'retryable' if retryable else 'not retryable'}")
            )
            if not retryable:
                return status, journey
        if not allow_fallbacks:
            return status, journey
    return journey[-1].status, journey


def demo_scenarios() -> dict[str, tuple[int, list[Step]]]:
    """The scenarios shown in the CLI, dashboard and failover tutorial."""

    def fleet():
        return [
            SimProvider("sim-provider-a", 0.037, script=[503]),
            SimProvider("sim-provider-b", 0.05, latency_ms=700),
            SimProvider("sim-provider-c", 0.07, latency_ms=900),
        ]

    return {
        "auto routing, cheapest provider returns 503": route(fleet()),
        "pinned to provider A, fallbacks disabled": route(fleet(), only=["sim-provider-a"], allow_fallbacks=False),
        "pinned to A and B, fallbacks allowed": route(fleet(), only=["sim-provider-a", "sim-provider-b"]),
        "provider A rate-limits (429), B times out": route(
            [
                SimProvider("sim-provider-a", 0.037, script=[429]),
                SimProvider("sim-provider-b", 0.05, latency_ms=30_000),
                SimProvider("sim-provider-c", 0.07, latency_ms=900),
            ],
            timeout_ms=10_000,
        ),
        "bad request (400) is not retried": route(
            [SimProvider("sim-provider-a", 0.037, script=[400]), SimProvider("sim-provider-b", 0.05)]
        ),
    }
