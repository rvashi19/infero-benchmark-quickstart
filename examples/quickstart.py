"""Your first Infero request: the same OpenAI SDK, a different base URL and key.

python examples/quickstart.py
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Before (OpenAI):
#   client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
#   model = "gpt-4o-mini"
#
# After (Infero): change the base URL and the key, and use a model id from /v1/models.
client = OpenAI(
    base_url="https://api.infero.xyz/v1",
    api_key=os.environ["INFERO_API_KEY"],
)
model = os.getenv("INFERO_MODEL", "gpt-oss-120b")

# with_raw_response gives us the HTTP headers as well as the parsed completion.
raw = client.chat.completions.with_raw_response.create(
    model=model,
    messages=[{"role": "user", "content": "In one sentence, what is an inference gateway?"}],
    max_tokens=200,
)
completion = raw.parse()

print(completion.choices[0].message.content)
print("served by:", raw.headers.get("x-infero-provider"))
print("tokens:", completion.usage.prompt_tokens, "in /", completion.usage.completion_tokens, "out")
