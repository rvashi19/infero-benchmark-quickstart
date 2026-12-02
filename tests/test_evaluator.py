import pytest

from benchmark.evaluator import clean, evaluate
from benchmark.models import PromptSpec
from benchmark.runner import load_prompts


def spec(method, **kw):
    return PromptSpec(id="T", category="t", prompt="p", method=method, **kw)


def test_clean_strips_think_and_code_fence():
    assert clean('<think>hmm</think>\n```json\n{"a": 1}\n```') == '{"a": 1}'


def test_exact_is_strict_but_unicode_normalized():
    s = spec("exact", expected="café")
    assert evaluate(s, "café")[0]
    assert evaluate(s, "café")[0]  # NFC: decomposed é equals composed é
    assert not evaluate(s, "Café")[0]


def test_normalized_ignores_case_space_and_trailing_period():
    assert evaluate(spec("normalized", expected="Canberra"), "  canberra. ")[0]
    assert not evaluate(spec("normalized", expected="Canberra"), "Sydney")[0]


@pytest.mark.parametrize(
    "text,ok",
    [("1081", True), ("The answer is 1,081", True), ("1081.0", True), ("47*23 = 1080", False), ("none", False)],
)
def test_numeric(text, ok):
    assert evaluate(spec("numeric", expected=1081, tolerance=0.01), text)[0] is ok


def test_choice_requires_allowed_label():
    s = spec("choice", expected="bug", choices=["billing", "bug"])
    assert evaluate(s, "Bug")[0] and not evaluate(s, "billing")[0]


def test_regex_full_match():
    s = spec("regex", pattern=r"[a-z]+ [a-z]+ [a-z]+")
    assert evaluate(s, "one two three")[0] and not evaluate(s, "one two three four")[0]


def test_json_schema():
    s = spec("json_schema", schema={"type": "object", "required": ["ok"], "properties": {"ok": {"const": True}}})
    assert evaluate(s, '{"ok": true}')[0]
    assert evaluate(s, 'Sure! {"ok": true}')[0]  # JSON surrounded by prose is still parsed
    assert not evaluate(s, '{"ok": false}')[0]
    ok, detail = evaluate(s, "{bad json")
    assert not ok and "JSON" in detail


def test_json_required_fields():
    s = spec("json_fields", expected={"name": "Ana", "age": 34})
    assert evaluate(s, '{"name": "ana", "age": 34, "extra": 1}')[0]
    ok, detail = evaluate(s, '{"name": "Ana"}')
    assert not ok and "age" in detail
    assert not evaluate(s, "[1, 2]")[0]


def test_no_text_is_wrong():
    assert evaluate(spec("exact", expected="x"), None) == (False, "no response text")


def test_every_dataset_reference_passes_its_own_check():
    prompts = load_prompts()
    assert len(prompts) == 100
    failing = [p.id for p in prompts if not evaluate(p, p.reference)[0]]
    assert failing == []
