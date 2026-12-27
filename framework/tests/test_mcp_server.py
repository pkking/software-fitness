"""Tests for the stdlib MCP stdio server and agent hook helper."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER = REPO_ROOT / "scripts" / "fitness_mcp_server.py"
HOOK = REPO_ROOT / "scripts" / "agent_post_edit_check.py"


def _rpc(requests):
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="\n".join(json.dumps(request) for request in requests) + "\n",
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


class McpServerTests(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        responses = _rpc(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ]
        )
        self.assertEqual(len(responses), 2)
        init, listing = responses
        self.assertEqual(init["result"]["serverInfo"]["name"], "software-fitness")
        self.assertIn("tools", init["result"]["capabilities"])
        names = {tool["name"] for tool in listing["result"]["tools"]}
        self.assertEqual(
            names,
            {
                "fitness_list_criteria",
                "fitness_list_evaluators",
                "fitness_validate",
                "fitness_run_evaluator",
                "fitness_scan",
                "fitness_discover",
                "fitness_evaluate",
            },
        )

    def test_list_criteria_and_evaluators(self):
        responses = _rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "fitness_list_criteria", "arguments": {"status": "approved"}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "fitness_list_evaluators", "arguments": {"status": "approved"}},
                },
            ]
        )
        criteria = json.loads(responses[0]["result"]["content"][0]["text"])
        evaluators = json.loads(responses[1]["result"]["content"][0]["text"])
        self.assertGreaterEqual(criteria["count"], 24)
        self.assertGreaterEqual(evaluators["count"], 24)
        self.assertTrue(all(item["status"] == "approved" for item in criteria["criteria"]))

    def test_validate_tool(self):
        responses = _rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "fitness_validate", "arguments": {}},
                }
            ]
        )
        payload = json.loads(responses[0]["result"]["content"][0]["text"])
        self.assertTrue(payload["ok"], payload)

    def test_invalid_arguments_return_tool_error(self):
        responses = _rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "fitness_run_evaluator",
                        "arguments": {"evaluator_id": "--help", "target": "."},
                    },
                }
            ]
        )
        self.assertTrue(responses[0]["result"]["isError"])

    def test_scan_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bad.py").write_text(
                "def fragile(p):\n    try:\n        return open(p).read()\n"
                "    except Exception:\n        return ''\n",
                encoding="utf-8",
            )
            responses = _rpc(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {
                            "name": "fitness_scan",
                            "arguments": {
                                "target": tmp,
                                "evaluator_id": "evaluator.code-quality.error-handling.explicit.rubric",
                            },
                        },
                    }
                ]
            )
        payload = json.loads(responses[0]["result"]["content"][0]["text"])
        self.assertEqual(payload["contract"], "software-fitness-scan/1.0")
        self.assertEqual(payload["target"]["source"], "local")
        self.assertEqual(payload["summary"]["status_counts"]["failed"], 1)

    def test_unknown_tool_returns_error(self):
        responses = _rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "nope", "arguments": {}},
                }
            ]
        )
        self.assertIn("error", responses[0])


class HookHelperTests(unittest.TestCase):
    def test_post_edit_check_passes(self):
        proc = subprocess.run(
            [sys.executable, str(HOOK)],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("post-edit check: OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
