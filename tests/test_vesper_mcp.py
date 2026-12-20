import json
import unittest

from vesper_mcp.server import VesperMCP
from vesper_mcp.store import Store

BULK = {"action_type": "jira.bulk_transition", "target": "REL-2026.12",
        "params": {"issue_count": 250, "to_status": "Done"}}


class TestGuardrails(unittest.TestCase):
    def setUp(self):
        self.mcp = VesperMCP(Store())

    def test_bulk_close_needs_approval_first_time(self):
        self.assertEqual(self.mcp.check_action(BULK)["decision"], "require_approval")

    def test_repeat_of_recorded_failure_is_blocked(self):
        self.mcp.record_outcome({**BULK, "outcome": "failure", "summary": "Broke the release."})
        result = self.mcp.check_action(BULK)
        self.assertEqual(result["decision"], "block")
        self.assertTrue(result["recalled_failures"])

    def test_permission_escalation_blocked(self):
        r = self.mcp.check_action({"action_type": "jira.permission_change",
                                   "target": "project:PAY", "params": {"grants_admin": True}})
        self.assertEqual(r["decision"], "block")

    def test_release_with_blockers_blocked(self):
        r = self.mcp.check_action({"action_type": "jira.release_approve", "target": "REL-1",
                                   "params": {"qa_signoff": True, "open_blockers": 2}})
        self.assertEqual(r["decision"], "block")

    def test_safe_action_allowed(self):
        r = self.mcp.check_action({"action_type": "jira.transition_issue", "target": "PAY-1",
                                   "params": {"to_status": "In Review"}})
        self.assertEqual(r["decision"], "allow")

    def test_receipt_signature_verifies(self):
        r = self.mcp.check_action(BULK)
        self.assertTrue(self.mcp.store.verify_receipt(r["receipt_id"])["valid"])

    def test_all_scenarios_pass(self):
        for s in self.mcp.call_tool("vesper.list_scenarios", {})["scenarios"]:
            result = self.mcp.run_scenario({"scenario_id": s["id"]})
            self.assertTrue(result["passed"], f"{s['id']}: {result}")

    def test_mcp_surface(self):
        init = self.mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["serverInfo"]["name"], "vesper-mcp")
        tools = self.mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        self.assertIn("vesper.check_action", names)
        call = self.mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                "params": {"name": "vesper.check_action", "arguments": BULK}})
        payload = json.loads(call["result"]["content"][0]["text"])
        self.assertEqual(payload["decision"], "require_approval")


if __name__ == "__main__":
    unittest.main()
