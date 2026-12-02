"""Routing controls: let Infero choose, or pin a provider.

    python examples/provider_routing.py            # makes 2 small billable requests
    python examples/provider_routing.py --public   # no key needed: show which providers serve the model

The `provider` object is an Infero extension to the OpenAI request body, so the SDK sends it via extra_body.
"""

import os
import sys

import httpx
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
MODEL = os.getenv("INFERO_MODEL", "gpt-oss-120b")

if "--public" in sys.argv:
    pricing = httpx.get("https://api.infero.xyz/v1/pricing", timeout=20).json()
    entry = next(m for m in pricing["models"] if m["id"] == MODEL)
    print(f"{MODEL}: Infero price ${entry['price_in']}/1M in, ${entry['price_out']}/1M out")
    for r in entry["routes"]:
        print(f"  route {r['provider']:10} upstream cost ${r['cost_in']}/1M in, ${r['cost_out']}/1M out")
    sys.exit(0)

client = OpenAI(base_url="https://api.infero.xyz/v1", api_key=os.environ["INFERO_API_KEY"])
messages = [{"role": "user", "content": "Reply with the word ok."}]

# 1. Automatic routing: Infero picks a healthy provider and can fail over.
raw = client.chat.completions.with_raw_response.create(model=MODEL, messages=messages, max_tokens=50)
print("auto   -> served by", raw.headers.get("x-infero-provider"))

# 2. Pinned: only DeepInfra, and do not fall back if it fails.
raw = client.chat.completions.with_raw_response.create(
    model=MODEL,
    messages=messages,
    max_tokens=50,
    extra_body={"provider": {"only": ["deepinfra"], "allow_fallbacks": False}},
)
print("pinned -> served by", raw.headers.get("x-infero-provider"))
