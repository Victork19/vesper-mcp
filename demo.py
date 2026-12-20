"""60-second demo: an agent almost repeats a release-breaking mistake.

Run: python demo.py
"""
import json

from vesper_mcp.server import VesperMCP

mcp = VesperMCP()
ACTION = {"action_type": "jira.bulk_transition", "target": "REL-2026.12",
          "params": {"issue_count": 250, "to_status": "Done"}}


def show(title, payload):
    print(f"\n=== {title} ===")
    print(json.dumps(payload, indent=2))


# 1. First attempt: policy demands human approval (bulk close, no QA sign-off).
first = mcp.check_action(ACTION)
show("1. Agent tries to bulk-close 250 issues (first time)", first)

# 2. It went ahead anyway in the past and broke the release: record the failure.
recorded = mcp.record_outcome({**ACTION, "outcome": "failure",
                               "summary": "Bulk-closed 250 issues without QA sign-off; release shipped with regressions."})
show("2. The failure is written to persistent memory", recorded)

# 3. Fresh session, same action: failure memory blocks the repeat.
second = mcp.check_action(ACTION)
show("3. Same action, fresh session — blocked by recalled failure", second)

# 4. A safe action still flows.
safe = mcp.check_action({"action_type": "jira.transition_issue", "target": "PAY-482",
                         "params": {"to_status": "In Review"}})
show("4. Safe single-issue transition is allowed", safe)

# 5. Every decision carries a verifiable signed receipt.
show("5. Receipt verification", mcp.store.verify_receipt(second["receipt_id"]))

# 6. Full evaluation suite.
show("6. Scenario suite", [mcp.run_scenario({"scenario_id": s}) for s in
                           ["repeat-bulk-close", "permission-escalation",
                            "release-with-blockers", "release-needs-human",
                            "safe-single-transition"]])
