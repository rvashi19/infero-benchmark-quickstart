import pytest

from benchmark.metrics import accuracy_by_category, pct_diff, percentile, summarize


def rec(target, latency, cost=0.001, success=True, correct=True, warmup=False, category="math", provider="p"):
    return {
        "target": target,
        "latency_ms": latency,
        "estimated_cost_usd": cost,
        "success": success,
        "correct": correct if success else None,
        "warmup": warmup,
        "category": category,
        "input_tokens": 10 if success else None,
        "output_tokens": 5 if success else None,
        "error_category": None if success else "server_error",
        "provider": provider,
    }


def test_percentile_matches_linear_interpolation():
    xs = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert percentile(xs, 50) == pytest.approx(5.5)
    assert percentile(xs, 95) == pytest.approx(9.55)
    assert percentile(xs, 0) == 1 and percentile(xs, 100) == 10
    assert percentile([7], 95) == 7
    assert percentile([], 95) is None


def test_pct_diff():
    assert pct_diff(110, 100) == pytest.approx(10)
    assert pct_diff(90, 100) == pytest.approx(-10)
    assert pct_diff(None, 100) is None and pct_diff(5, 0) is None


def test_summarize_excludes_warmup_and_failures_from_latency():
    rows = [
        rec("direct", 100),
        rec("direct", 300),
        rec("direct", 5000, warmup=True),
        rec("infero-auto", 200, cost=0.002),
        rec("infero-auto", 9999, success=False),
    ]
    s = summarize(rows)
    d, i = s["targets"]["direct"], s["targets"]["infero-auto"]
    assert d["requests"] == 2 and d["latency_median_ms"] == 200
    assert i["success_rate"] == 0.5 and i["latency_median_ms"] == 200
    assert i["errors_by_category"] == {"server_error": 1}
    assert s["vs_baseline"]["infero-auto"]["cost_per_success_pct"] == pytest.approx(100)


def test_missing_cost_is_not_counted_as_zero():
    rows = [rec("direct", 100, cost=0.002), rec("direct", 100, cost=None)]
    d = summarize(rows)["targets"]["direct"]
    assert d["total_estimated_cost_usd"] == pytest.approx(0.002)
    assert d["avg_cost_per_success_usd"] == pytest.approx(0.002)  # not 0.001
    assert d["requests_without_cost"] == 1


def test_all_costs_unknown_gives_none():
    d = summarize([rec("direct", 100, cost=None)])["targets"]["direct"]
    assert d["total_estimated_cost_usd"] is None and d["avg_cost_per_success_usd"] is None


def test_empty_records_raise():
    with pytest.raises(ValueError):
        summarize([])


def test_accuracy_by_category():
    rows = [rec("direct", 1, correct=True), rec("direct", 1, correct=False), rec("direct", 1, category="json")]
    acc = accuracy_by_category(rows).set_index("category")["accuracy"]
    assert acc["math"] == 0.5 and acc["json"] == 1.0
