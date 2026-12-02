import json
from collections import Counter

import pytest

from benchmark import runner
from benchmark.client import CallResult
from benchmark.pricing import Price
from benchmark.runner import (
    BudgetExceeded,
    Settings,
    build_plan,
    build_targets,
    check_budget,
    load_prompts,
    preflight,
    run,
)

PRICE = Price(0.04, 0.2, "test", "now")


def test_plan_is_seeded_interleaved_and_complete():
    s = Settings()
    prompts, targets = load_prompts(limit=20), build_targets(s)
    plan = build_plan(prompts, targets, seed=1)
    assert plan == build_plan(prompts, targets, seed=1)  # reproducible
    assert plan != build_plan(prompts, targets, seed=2)
    assert Counter(p.id for p, _ in plan) == {p.id: 3 for p in prompts}  # every target sees every prompt
    # interleaved: each block of 3 consecutive requests is one prompt across all three targets
    for i in range(0, len(plan), 3):
        block = plan[i : i + 3]
        assert len({p.id for p, _ in block}) == 1 and {t.name for _, t in block} == set(s.targets)


def test_smoke_subset_spreads_across_categories():
    assert len({p.category for p in load_prompts(limit=5)}) == 5


def test_empty_dataset_rejected(tmp_path):
    f = tmp_path / "empty.json"
    f.write_text(json.dumps({"prompts": []}))
    with pytest.raises(ValueError, match="no prompts"):
        load_prompts(f)


def test_duplicate_ids_rejected(tmp_path):
    p = {"id": "A", "category": "c", "prompt": "x", "method": "exact", "expected": "x"}
    f = tmp_path / "dup.json"
    f.write_text(json.dumps([p, p]))
    with pytest.raises(ValueError, match="unique"):
        load_prompts(f)


def test_pinned_target_uses_documented_routing_body():
    pinned = next(t for t in build_targets(Settings()) if t.name == "infero-pinned")
    assert pinned.extra_body == {"provider": {"only": ["deepinfra"], "allow_fallbacks": False}}


def test_budget_guard_blocks_expensive_runs():
    s = Settings(max_budget_usd=0.0001)
    targets = build_targets(s)
    plan = build_plan(load_prompts(), targets, 42)
    pf = preflight(plan, targets, s, offline=True)
    assert pf.max_cost_usd and pf.max_cost_usd > 0.0001
    with pytest.raises(BudgetExceeded, match="exceeds"):
        check_budget(pf, s)


def test_budget_guard_blocks_unpriced_targets_unless_accepted():
    s = Settings(direct_base_url="https://some-other-provider.test/v1")
    targets = build_targets(s)
    pf = preflight(build_plan(load_prompts(limit=5), targets, 1), targets, s, offline=True)
    assert pf.unpriced_targets == ["direct"] and pf.max_cost_usd is None
    with pytest.raises(BudgetExceeded, match="No verified price"):
        check_budget(pf, s)
    check_budget(pf, s, accept_unpriced=True)


def test_synthetic_run_is_labeled_and_never_calls_the_api(mocker):
    spy = mocker.patch.object(runner, "chat")
    s = Settings(warmup=0)
    targets = build_targets(s)
    records = run(build_plan(load_prompts(limit=5), targets, 1), targets, s, {}, synthetic=True)
    assert len(records) == 15 and all(r.synthetic for r in records)
    assert records[0].run_id.endswith("-demo")
    spy.assert_not_called()


def test_live_run_with_mocked_api(mocker, monkeypatch):
    monkeypatch.setenv("INFERO_API_KEY", "sk-test")
    monkeypatch.setenv("DIRECT_PROVIDER_API_KEY", "sk-test")
    prompts = load_prompts(limit=2)
    answers = {p.prompt: p.reference for p in prompts}
    mocker.patch.object(
        runner,
        "chat",
        side_effect=lambda client, model, prompt, **kw: CallResult(
            True,
            http_status=200,
            latency_ms=100,
            provider="deepinfra" if kw.get("extra_body") else "novita",
            text=answers.get(prompt, "ok"),
            input_tokens=10,
            output_tokens=5,
            total_tokens=15,
        ),
    )
    s = Settings(warmup=1)
    targets = build_targets(s)
    records = run(build_plan(prompts, targets, 1), targets, s, {t.name: PRICE for t in targets}, synthetic=False)
    assert len(records) == 3 + 6  # 1 warm-up per target + 2 prompts x 3 targets
    real = [r for r in records if not r.warmup]
    assert all(r.success and r.correct and not r.synthetic for r in real)
    assert {r.provider for r in real if r.target == "infero-pinned"} == {"deepinfra"}
    assert real[0].estimated_cost_usd == pytest.approx((10 * 0.04 + 5 * 0.2) / 1e6)


def test_missing_api_key_fails_before_sending(monkeypatch):
    monkeypatch.delenv("INFERO_API_KEY", raising=False)
    s = Settings(targets=["infero-auto"])
    targets = build_targets(s)
    with pytest.raises(RuntimeError, match="INFERO_API_KEY"):
        run(build_plan(load_prompts(limit=1), targets, 1), targets, s, {}, synthetic=False)


def test_retries_only_retryable_errors(mocker):
    mocker.patch.object(runner.time, "sleep")
    results = iter([CallResult(False, error_category="rate_limit"), CallResult(True, text="ok")])
    res, attempts = runner._call_with_retries(lambda: next(results), retries=2)
    assert res.success and attempts == 2
    res, attempts = runner._call_with_retries(lambda: CallResult(False, error_category="auth"), retries=5)
    assert attempts == 1  # auth errors are never retried
