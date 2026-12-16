import json
import unittest

from scan.mcp_server import handle
from scan.slack_digest import build_payload, should_retry


class Slack(unittest.TestCase):
    def test_dedup_band_and_scam_drop(self):
        payload = build_payload([
            {"title": "Python bot", "rank": 22, "source": "hn", "url": "https://example.com/a", "flags": []},
            {"title": "dup", "rank": 30, "source": "hn", "url": "https://example.com/a", "flags": []},
            {"title": "fee", "rank": 40, "source": "reddit", "url": "https://example.com/b", "flags": ["scam-risk"]},
            {"title": "Sheets cleanup", "rank": 9, "source": "hn", "url": "https://example.com/c", "flags": []},
        ])
        self.assertEqual(payload["bands"], ["high", "mid"])
        self.assertIn("Python bot", payload["text"])
        self.assertNotIn("fee", payload["text"])

    def test_retry_only_on_transient_status(self):
        self.assertTrue(should_retry(429))
        self.assertTrue(should_retry(503))
        self.assertFalse(should_retry(400))
        self.assertFalse(should_retry(404))


class Framing(unittest.TestCase):
    def test_parse_pay_tool_writes_a_result(self):
        sent = []

        def capture(msg_id, result):
            sent.append((msg_id, result))

        import scan.mcp_server as mcp
        orig = mcp._send
        mcp._send = capture
        try:
            handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "parse_pay", "arguments": {"text": "$50/hr"}}})
        finally:
            mcp._send = orig
        body = json.loads(sent[0][1]["content"][0]["text"])
        self.assertEqual(body["kind"], "hourly")
        self.assertEqual(body["usd"], 50)
