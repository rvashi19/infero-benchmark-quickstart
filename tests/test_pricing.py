import pytest

from benchmark.pricing import Price, deepinfra_price, estimate_cost, infero_price, resolve_price

P = Price(0.04, 0.20, "test", "now")


def test_cost_prices_input_and_output_separately():
    # 1,000 in x $0.04/1M + 2,000 out x $0.20/1M = 0.00004 + 0.0004
    assert estimate_cost(P, 1000, 2000) == pytest.approx(0.00044)


@pytest.mark.parametrize("price,tin,tout", [(None, 10, 10), (P, None, 10), (P, 10, None)])
def test_unknown_inputs_give_unknown_cost_not_zero(price, tin, tout):
    assert estimate_cost(price, tin, tout) is None


def test_zero_tokens_is_zero_cost():
    assert estimate_cost(P, 0, 0) == 0


def test_parse_infero_pricing_shape():
    data = {"models": [{"id": "gpt-oss-120b", "price_in": 0.039, "price_out": 0.18, "routes": []}]}
    p = infero_price(data, "gpt-oss-120b", "src", "ts")
    assert (p.input_per_m, p.output_per_m) == (0.039, 0.18)
    assert infero_price(data, "missing-model", "src", "ts") is None


def test_parse_deepinfra_pricing_shape():
    data = {
        "data": [{"id": "openai/gpt-oss-120b", "metadata": {"pricing": {"input_tokens": 0.037, "output_tokens": 0.17}}}]
    }
    assert deepinfra_price(data, "openai/gpt-oss-120b", "s", "t").output_per_m == 0.17
    assert deepinfra_price({"data": [{"id": "x", "metadata": None}]}, "x", "s", "t") is None


def test_unknown_vendor_is_unpriced():
    assert resolve_price("someprovider:model-x", offline=True) is None


def test_snapshot_prices_resolve_offline():
    p = resolve_price("infero:gpt-oss-120b", offline=True)
    assert p is not None and p.source.startswith("snapshot:")
