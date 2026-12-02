"""Tests for the SIMULATED failover model (not Infero's production router)."""

from benchmark.failover import SimProvider, demo_scenarios, route


def fleet():
    return [SimProvider("b", 0.05), SimProvider("a", 0.03, script=[503]), SimProvider("c", 0.07)]


def test_cheapest_first_then_fallback_on_503():
    status, journey = route(fleet())
    assert status == 200
    assert [(s.provider, s.status) for s in journey] == [("a", 503), ("b", 200)]


def test_pinned_without_fallbacks_surfaces_the_error():
    status, journey = route(fleet(), only=["a"], allow_fallbacks=False)
    assert status == 503 and len(journey) == 1


def test_only_limits_the_candidate_set():
    status, journey = route(fleet(), only=["a", "c"])
    assert [s.provider for s in journey] == ["a", "c"] and status == 200


def test_non_retryable_error_stops_immediately():
    status, journey = route([SimProvider("a", 0.01, script=[400]), SimProvider("b", 0.02)])
    assert status == 400 and len(journey) == 1


def test_timeout_moves_to_next_provider():
    status, journey = route([SimProvider("a", 0.01, latency_ms=20_000), SimProvider("b", 0.02)], timeout_ms=5_000)
    assert journey[0].outcome == "timeout" and status == 200


def test_all_providers_fail():
    status, journey = route([SimProvider("a", 0.01, script=[503]), SimProvider("b", 0.02, script=[500])])
    assert status == 500 and len(journey) == 2


def test_unknown_pinned_provider():
    assert route(fleet(), only=["nope"]) == (404, [])


def test_demo_scenarios_run():
    assert len(demo_scenarios()) == 5
