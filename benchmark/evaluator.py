"""Deterministic answer checking. No LLM judge, and model output is never executed."""

from __future__ import annotations

import json
import re
import unicodedata

import jsonschema

from benchmark.models import PromptSpec

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n?(.*?)\n?```$", re.DOTALL)
_NUMBER = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")


def clean(text: str) -> str:
    """Remove reasoning blocks and a surrounding markdown code fence, then trim."""
    text = _THINK.sub("", text or "").strip()
    m = _FENCE.match(text)
    return (m.group(1) if m else text).strip()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", clean(text)).casefold()
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" \"'`.!")


def _parse_json(text: str):
    body = clean(text)
    try:
        return json.loads(body), None
    except json.JSONDecodeError:
        # Accept a single JSON object surrounded by prose, e.g. "Here it is: {...}"
        start, end = body.find("{"), body.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(body[start : end + 1]), None
            except json.JSONDecodeError as e:
                return None, f"invalid JSON: {e.msg}"
        return None, "no JSON object found"


def evaluate(spec: PromptSpec, text: str | None) -> tuple[bool, str]:
    """Return (correct, explanation)."""
    if not text:
        return False, "no response text"
    m = spec.method
    if m == "exact":
        got = unicodedata.normalize("NFC", clean(text))
        ok = got == unicodedata.normalize("NFC", str(spec.expected))
        return ok, "exact match" if ok else f"expected {spec.expected!r}, got {got[:80]!r}"
    if m == "normalized":
        ok = normalize(text) == normalize(str(spec.expected))
        return ok, "normalized match" if ok else f"expected {spec.expected!r}, got {normalize(text)[:80]!r}"
    if m == "choice":
        got = normalize(text)
        labels = [normalize(c) for c in spec.choices or []]
        ok = got == normalize(str(spec.expected)) and got in labels
        return ok, "label match" if ok else f"expected {spec.expected!r}, got {got[:40]!r}"
    if m == "numeric":
        nums = _NUMBER.findall(clean(text))
        if not nums:
            return False, "no number in response"
        # The last number is the answer; earlier ones are usually working shown by the model.
        value = float(nums[-1].replace(",", ""))
        ok = abs(value - float(spec.expected)) <= spec.tolerance
        return ok, f"numeric {value} vs {spec.expected}"
    if m == "regex":
        ok = re.fullmatch(spec.pattern or "", clean(text), re.DOTALL) is not None
        return ok, "pattern matched" if ok else f"did not match /{spec.pattern}/"
    if m in ("json_schema", "json_fields"):
        data, err = _parse_json(text)
        if err:
            return False, err
        if m == "json_schema":
            try:
                jsonschema.validate(data, spec.schema_ or {})
            except jsonschema.ValidationError as e:
                return False, f"schema: {e.message[:120]}"
            return True, "valid against schema"
        if not isinstance(data, dict):
            return False, "expected a JSON object"
        for key, want in (spec.expected or {}).items():
            if key not in data:
                return False, f"missing field {key!r}"
            if normalize(str(data[key])) != normalize(str(want)):
                return False, f"field {key!r}: expected {want!r}, got {data[key]!r}"
        return True, "required fields present and correct"
    return False, f"unknown method {m}"
