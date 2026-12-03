import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
LEGACY = "2025-11-25"
MODERN = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"


def request(identifier, method, params=None):
    value = {"jsonrpc": "2.0", "id": identifier, "method": method}
    if params is not None:
        value["params"] = params
    return value


def call(identifier, name, arguments, extra=None):
    return request(identifier, "tools/call", {"name": name, "arguments": arguments, **(extra or {})})


def legacy_session():
    return [
        request(1, "initialize", {"protocolVersion": LEGACY, "capabilities": {},
                                  "clientInfo": {"name": "tests", "version": "1.0"}}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]


def modern_meta():
    return {"_meta": {PREFIX + "protocolVersion": MODERN, PREFIX + "clientCapabilities": {}}}


class McpTests(unittest.TestCase):
    def exchange(self, messages, fixture="examples/pipeline.csv"):
        response = subprocess.run(
            [sys.executable, "-B", "server.py", "--csv", fixture], cwd=ROOT,
            input="".join(json.dumps(message) + "\n" for message in messages),
            text=True, capture_output=True, timeout=5,
        )
        self.assertEqual(response.returncode, 0, response.stderr)
        return {message["id"]: message for message in map(json.loads, response.stdout.splitlines())}

    def test_legacy_oracle_and_row_order(self):
        messages = legacy_session() + [
            request(2, "tools/list"),
            call(3, "pipeline_summary", {"lookback_days": 30}),
            call(4, "campaign_breakdown", {"lookback_days": 30}),
        ]
        responses = self.exchange(messages)
        self.assertEqual(responses[1]["result"]["protocolVersion"], LEGACY)
        self.assertEqual(set(responses), {1, 2, 3, 4})
        tools = responses[2]["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["campaign_breakdown", "pipeline_summary"])
        self.assertTrue(all(tool["annotations"]["readOnlyHint"] for tool in tools))
        summary = responses[3]["result"]["structuredContent"]
        self.assertEqual((summary["opportunities"], summary["pipeline_usd"], summary["won_usd"]),
                         (2, 250, 100))
        campaigns = responses[4]["result"]["structuredContent"]
        self.assertFalse(campaigns["additive_across_campaigns"])
        self.assertEqual(
            [(row["campaign_id"], row["opportunities"], row["qualifying_touch_links"])
             for row in campaigns["campaigns"]],
            [("campaign-a", 2, 2), ("campaign-b", 2, 2)],
        )
        self.assertEqual(responses, self.exchange(messages, "examples/pipeline-reordered.csv"))

    def test_path_argument_and_bad_window_are_rejected(self):
        responses = self.exchange(legacy_session() + [
            call(2, "pipeline_summary", {"lookback_days": 0}),
            call(3, "pipeline_summary", {"lookback_days": 30, "csv_path": "another.csv"}),
        ])
        self.assertTrue(responses[2]["result"]["isError"])
        self.assertIn("1 to 365", responses[2]["result"]["content"][0]["text"])
        self.assertTrue(responses[3]["result"]["isError"])
        self.assertIn("lookback_days", responses[3]["result"]["content"][0]["text"])

    def test_current_discovery_and_stateless_call(self):
        metadata = modern_meta()
        responses = self.exchange([
            call(1, "pipeline_summary", {"lookback_days": 30}, metadata),
            request(2, "server/discover", metadata),
            request(3, "tools/list", metadata),
            request(4, "tools/list", {"_meta": {PREFIX + "protocolVersion": MODERN}}),
        ])
        self.assertEqual(responses[1]["result"]["resultType"], "complete")
        self.assertEqual(responses[1]["result"]["structuredContent"]["pipeline_usd"], 250)
        self.assertIn(MODERN, responses[2]["result"]["supportedVersions"])
        self.assertEqual(len(responses[3]["result"]["tools"]), 2)
        self.assertEqual(responses[4]["error"]["code"], -32602)


if __name__ == "__main__":
    unittest.main()
