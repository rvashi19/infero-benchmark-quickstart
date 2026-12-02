"""The same request sent straight to a provider (DeepInfra's OpenAI-compatible API by default).

    python examples/direct_provider.py

Note the model id differs: DeepInfra calls it "openai/gpt-oss-120b", Infero calls it "gpt-oss-120b".
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    base_url=os.getenv("DIRECT_PROVIDER_BASE_URL", "https://api.deepinfra.com/v1/openai"),
    api_key=os.environ["DIRECT_PROVIDER_API_KEY"],
)
completion = client.chat.completions.create(
    model=os.getenv("DIRECT_PROVIDER_MODEL", "openai/gpt-oss-120b"),
    messages=[{"role": "user", "content": "In one sentence, what is an inference gateway?"}],
    max_tokens=200,
)
print(completion.choices[0].message.content)
print("tokens:", completion.usage.prompt_tokens, "in /", completion.usage.completion_tokens, "out")
