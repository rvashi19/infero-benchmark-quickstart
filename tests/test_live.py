"""Optional live smoke tests. Skipped unless RUN_LIVE_TESTS=1. The chat test makes ONE tiny billable request.

RUN_LIVE_TESTS=1 pytest tests/test_live.py -v
"""

import os

import pytest

from benchmark.client import INFERO_BASE_URL, chat, make_client
from benchmark.routing import load_all

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="set RUN_LIVE_TESTS=1 to run")


def test_public_endpoints_have_expected_shape():
    pub = load_all(offline=False)
    assert pub["models"]["data"]["data"] and "price_in" in pub["pricing"]["data"]["models"][0]
    assert "last_24h" in pub["status"]["data"]


@pytest.mark.skipif(not os.getenv("INFERO_API_KEY"), reason="INFERO_API_KEY not set")
def test_one_infero_chat_completion():
    client = make_client(INFERO_BASE_URL, os.environ["INFERO_API_KEY"])
    r = chat(client, os.getenv("INFERO_MODEL", "gpt-oss-120b"), "Reply with the word ok.", max_tokens=64)
    assert r.success, r.error_detail
    assert r.provider, "expected an x-infero-provider header"
