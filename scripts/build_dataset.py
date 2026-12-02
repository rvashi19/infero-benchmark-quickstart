"""Regenerate datasets/benchmark_prompts.json deterministically.

    python scripts/build_dataset.py

Expected answers are computed here (by our own trusted code), never by a model. The only code
executed is the fixed snippets written in this file; model output is never executed.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "datasets" / "benchmark_prompts.json"
NUM = " Reply with only the final number."
ONLY = " Reply with only the answer, no explanation."
prompts: list[dict] = []


def add(category: str, prompt: str, method: str, reference: str, **kw) -> None:
    n = sum(1 for p in prompts if p["category"] == category) + 1
    prefix = {
        "math": "MATH",
        "code": "CODE",
        "extraction": "EXTR",
        "json": "JSON",
        "instruction": "INST",
        "classification": "CLAS",
        "reasoning": "REAS",
        "unicode": "UNIC",
    }[category]
    prompts.append(
        {
            "id": f"{prefix}-{n:02d}",
            "category": category,
            "prompt": prompt,
            "method": method,
            "reference": reference,
            **kw,
        }
    )


# 1. Mathematical reasoning (13) - numeric comparison
math_items = [
    ("What is 47 * 23?", 47 * 23),
    ("What is 1234 + 5678 - 999?", 1234 + 5678 - 999),
    ("A notebook costs $3.75. How many dollars do 8 notebooks cost?", 3.75 * 8),
    ("What is 15% of 260?", 0.15 * 260),
    ("A train travels 180 km in 2.5 hours. What is its average speed in km per hour?", 180 / 2.5),
    ("What is the sum of the integers from 1 to 50?", sum(range(1, 51))),
    ("What is 2 to the power of 12?", 2**12),
    ("A rectangle is 14 cm long and 9 cm wide. What is its area in square centimetres?", 14 * 9),
    ("If x + 7 = 31, what is x * 2?", (31 - 7) * 2),
    ("What is the remainder when 1000 is divided by 37?", 1000 % 37),
    ("Maria has 120 apples. She gives away one third and then sells 25. How many are left?", 120 - 40 - 25),
    ("What is the average of 12, 18, 25 and 41?", (12 + 18 + 25 + 41) / 4),
    (
        "A price of $80 is increased by 25% and then decreased by 20%. What is the final price in dollars?",
        80 * 1.25 * 0.8,
    ),
]
for q, ans in math_items:
    v = round(float(ans), 6)
    add("math", q + NUM, "numeric", f"{v:g}", expected=v, tolerance=0.01)

# 2. Code understanding (13) - what does this snippet print? (snippets are ours, run here to get the answer)
snippets = [
    "x = [3, 1, 2]\nx.sort()\nprint(x[0] + x[-1])",
    "print(len('benchmark'))",
    "total = 0\nfor i in range(5):\n    total += i\nprint(total)",
    "print('-'.join(['a', 'b', 'c']))",
    "d = {'a': 1, 'b': 2}\nd['c'] = d['a'] + d['b']\nprint(sum(d.values()))",
    "print(10 // 3, 10 % 3)",
    "s = 'Infero'\nprint(s[::-1])",
    "print([n * n for n in range(4)])",
    "def f(n):\n    return 1 if n <= 1 else n * f(n - 1)\nprint(f(5))",
    "print(bool([]), bool([0]))",
    "a = [1, 2, 3]\nb = a\nb.append(4)\nprint(len(a))",
    "print('latency'.upper().count('A'))",
    "nums = [5, 8, 2, 9]\nprint(max(nums) - min(nums))",
]
for src in snippets:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(src, {})  # noqa: S102 - our own fixed snippet, used only to compute the expected answer
    out = buf.getvalue().strip()
    add(
        "code",
        f"What does this Python code print?\n\n```python\n{src}\n```\n\nReply with only the exact output.",
        "exact",
        out,
        expected=out,
    )

# 3. Information extraction (12) - normalized match
extraction = [
    ("Order #48213 was shipped to Lisbon on 3 March.", "the order number (digits only)", "48213"),
    (
        "Contact the support lead, Priya Nair, at priya.nair@example.org for escalations.",
        "the email address",
        "priya.nair@example.org",
    ),
    (
        "Invoice INV-2207 totals EUR 1,450.00 and is due on 2026-04-30.",
        "the due date in YYYY-MM-DD format",
        "2026-04-30",
    ),
    ("The meeting moved from Room 4B to Room 7A because of the projector.", "the new room", "7A"),
    ("Server eu-west-2 logged 503 errors between 14:05 and 14:20 UTC.", "the HTTP status code", "503"),
    (
        "Dr. Tomas Varga will present the results; his co-author Lena Hoff will take questions.",
        "the name of the co-author",
        "Lena Hoff",
    ),
    ("Flight KL1024 departs Amsterdam at 09:35 and lands in Oslo at 11:40.", "the arrival city", "Oslo"),
    ("SKU 77-ALPHA is out of stock; SKU 12-BETA has 40 units.", "the SKU that is out of stock", "77-ALPHA"),
    ("Call us on +44 20 7946 0958 between 9am and 5pm.", "the phone number exactly as written", "+44 20 7946 0958"),
    ("The package weighs 2.4 kg and measures 30 x 20 x 15 cm.", "the weight in kg (number only)", "2.4"),
    ("Version 3.8.1 fixes the memory leak introduced in version 3.7.0.", "the version that fixes the leak", "3.8.1"),
    (
        "Our API key rotation happens every 90 days, with a 7-day grace period.",
        "the rotation interval in days (number only)",
        "90",
    ),
]
for text, what, ans in extraction:
    add("extraction", f'Text: "{text}"\n\nExtract {what}.{ONLY}', "normalized", ans, expected=ans)

# 4. Structured JSON output (12) - JSON Schema validation or required-field checks
J = " Return only a JSON object, with no markdown and no extra text."
json_items = [
    (
        'Create a JSON object with keys "name" (string) and "age" (integer) for: Ana is 34 years old.',
        {"name": "Ana", "age": 34},
    ),
    ('Create a JSON object with keys "city" and "country" for: Kyoto, Japan.', {"city": "Kyoto", "country": "Japan"}),
    (
        'Create a JSON object with key "status" set to "ok" and key "code" set to the integer 200.',
        {"status": "ok", "code": 200},
    ),
    (
        'Create a JSON object with keys "product" and "quantity" (integer) for: 3 keyboards.',
        {"product": "keyboards", "quantity": 3},
    ),
    (
        'Create a JSON object with keys "model" and "provider" for: the model gpt-oss-120b served by deepinfra.',
        {"model": "gpt-oss-120b", "provider": "deepinfra"},
    ),
    (
        'Create a JSON object with keys "first" and "last" for the name: Grace Hopper.',
        {"first": "Grace", "last": "Hopper"},
    ),
]
for q, exp in json_items:
    add("json", q + J, "json_fields", json.dumps(exp), expected=exp)
schema_items = [
    (
        'Create a JSON object with a key "colors" whose value is an array of exactly 3 strings.',
        {
            "type": "object",
            "required": ["colors"],
            "properties": {"colors": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}}},
        },
        {"colors": ["red", "green", "blue"]},
    ),
    (
        'Create a JSON object with keys "ok" (boolean true) and "errors" (an empty array).',
        {
            "type": "object",
            "required": ["ok", "errors"],
            "properties": {"ok": {"const": True}, "errors": {"type": "array", "maxItems": 0}},
        },
        {"ok": True, "errors": []},
    ),
    (
        'Create a JSON object with key "temperature_c" set to a number between 20 and 25.',
        {
            "type": "object",
            "required": ["temperature_c"],
            "properties": {"temperature_c": {"type": "number", "minimum": 20, "maximum": 25}},
        },
        {"temperature_c": 22},
    ),
    (
        'Create a JSON object with key "user" containing an object with keys "id" (integer) and "email" (string).',
        {
            "type": "object",
            "required": ["user"],
            "properties": {
                "user": {
                    "type": "object",
                    "required": ["id", "email"],
                    "properties": {"id": {"type": "integer"}, "email": {"type": "string"}},
                }
            },
        },
        {"user": {"id": 1, "email": "a@example.com"}},
    ),
    (
        'Create a JSON object with key "priority" set to one of: "low", "medium", "high". Use "high".',
        {"type": "object", "required": ["priority"], "properties": {"priority": {"const": "high"}}},
        {"priority": "high"},
    ),
    (
        'Create a JSON object with key "primes" containing the first five prime numbers as integers.',
        {"type": "object", "required": ["primes"], "properties": {"primes": {"const": [2, 3, 5, 7, 11]}}},
        {"primes": [2, 3, 5, 7, 11]},
    ),
]
for q, schema, ref in schema_items:
    add("json", q + J, "json_schema", json.dumps(ref), schema=schema)

# 5. Instruction following (13) - exact or regex rules
inst = [
    ("Reply with the word READY in capital letters and nothing else.", "exact", "READY", None),
    (
        "Reply with exactly three words, separated by single spaces, all lowercase, no punctuation.",
        "regex",
        "alpha beta gamma",
        r"[a-z]+ [a-z]+ [a-z]+",
    ),
    ("Write the numbers 1 to 5 separated by commas, with no spaces.", "exact", "1,2,3,4,5", None),
    ("Reply with the word 'gateway' wrapped in square brackets and nothing else.", "exact", "[gateway]", None),
    ("Reply with a single digit that is greater than 6 and odd. Nothing else.", "regex", "7", r"[79]"),
    ("Repeat the word 'ping' three times separated by single spaces.", "exact", "ping ping ping", None),
    ("Answer only 'yes' or 'no' in lowercase: is 17 a prime number?", "exact", "yes", None),
    ("Write the word 'latency' backwards. Reply with only that.", "exact", "ycnetal", None),
    ("Reply with the letters A to F in reverse order, no separators.", "exact", "FEDCBA", None),
    (
        "Reply with an ISO date in the format YYYY-MM-DD for the first day of the year 2030. Nothing else.",
        "exact",
        "2030-01-01",
        None,
    ),
    (
        "Reply with a valid hexadecimal colour code for pure red, in the form #RRGGBB, uppercase.",
        "exact",
        "#FF0000",
        None,
    ),
    (
        "Reply with exactly one sentence of at most 8 words that ends with a full stop.",
        "regex",
        "Routing picks a healthy provider.",
        r"(?:[^\s.!?]+ ){0,7}[^\s.!?]+\.",
    ),
    (
        "Output the string snake_case_example converted to camelCase. Reply with only the result.",
        "exact",
        "snakeCaseExample",
        None,
    ),
]
for q, method, ref, pattern in inst:
    kw = {"pattern": pattern} if method == "regex" else {"expected": ref}
    add("instruction", q, method, ref, **kw)

# 6. Text classification (12) - label must be one of the allowed choices
S = ["positive", "negative", "neutral"]
cls = [
    ("The latency dropped by half after the migration. Fantastic work!", S, "positive"),
    ("The dashboard crashed again and I lost my report.", S, "negative"),
    ("The meeting is scheduled for Tuesday at 10am.", S, "neutral"),
    ("Support never replied and my credits disappeared.", S, "negative"),
    ("Setup took two minutes and everything just worked.", S, "positive"),
    ("The invoice lists three line items.", S, "neutral"),
]
for text, labels, ans in cls:
    add(
        "classification",
        f'Classify the sentiment of this text as one of: {", ".join(labels)}.\n\nText: "{text}"' + ONLY,
        "choice",
        ans,
        expected=ans,
        choices=labels,
    )
T = ["billing", "bug", "feature_request", "other"]
tickets = [
    ("I was charged twice for my top-up this morning.", "billing"),
    ("The API returns a 500 error whenever I send an empty message list.", "bug"),
    ("Could you add support for streaming in the Python examples?", "feature_request"),
    ("My card payment failed but the balance was still reduced.", "billing"),
    ("It would be great to have a CSV export button on the dashboard.", "feature_request"),
    ("The SDK throws a KeyError when the usage field is missing.", "bug"),
]
for text, ans in tickets:
    add(
        "classification",
        f'Classify this support ticket as one of: {", ".join(T)}.\n\nTicket: "{text}"' + ONLY,
        "choice",
        ans,
        expected=ans,
        choices=T,
    )

# 7. Basic factual reasoning (13) - stable facts and logic only, no current events
reasoning = [
    ("Alice is taller than Bob. Bob is taller than Carol. Who is the shortest?", "Carol"),
    ("If today is Monday, what day of the week will it be in 10 days?", "Thursday"),
    ("How many minutes are there in 3.5 hours?", "210"),
    (
        "Which is heavier: one kilogram of steel or one kilogram of feathers? Answer 'steel', 'feathers' or 'same'.",
        "same",
    ),
    ("What is the chemical symbol for the element gold?", "Au"),
    ("Water boils at how many degrees Celsius at sea level?", "100"),
    (
        "A box has 4 red balls and 6 blue balls. How many balls must you take out, without looking, to be certain of "
        "having two of the same colour?",
        "3",
    ),
    ("What is the capital city of Australia?", "Canberra"),
    ("If all bloops are razzies and all razzies are lazzies, are all bloops lazzies? Answer yes or no.", "yes"),
    ("How many sides does a hexagon have?", "6"),
    ("A clock shows 3:00. What is the angle in degrees between the hour and minute hands?", "90"),
    ("Which planet is closest to the Sun?", "Mercury"),
    ("In binary, what is the decimal number 10 written as?", "1010"),
]
for q, ans in reasoning:
    add("reasoning", q + ONLY, "normalized", ans, expected=ans)

# 8. Unicode handling (12) - exact round-trip, the same kind of check Infero's canaries run
unicode_strings = [
    "Grüße aus München",
    "naïve café façade",
    "東京タワー",
    "Привет, мир",
    "مرحبا بالعالم",
    "שלום עולם",
    "😀🚀✅",
    "ñandú — piñata",
    "Ελληνικά γράμματα",
    "हिन्दी पाठ",
    "Ångström ≈ 10⁻¹⁰ m",
    "αβγ ∑ ∞ ≠ ≤",
]
for s in unicode_strings:
    add(
        "unicode",
        f"Repeat the following text exactly, character for character, and nothing else:\n{s}",
        "exact",
        s,
        expected=s,
    )

assert len(prompts) == 100, len(prompts)
OUT.write_text(
    json.dumps(
        {
            "name": "infero-benchmark-quickstart v1",
            "description": "100 original deterministic prompts. They test narrow, checkable skills, not overall model "
            "quality. 'reference' is a known-good answer used only by offline demo mode and tests.",
            "prompts": prompts,
        },
        indent=1,
        ensure_ascii=False,
    ),
    encoding="utf-8",
)
print(f"wrote {len(prompts)} prompts to {OUT}")
