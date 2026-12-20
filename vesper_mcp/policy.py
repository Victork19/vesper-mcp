"""Guardrail policy for consequential Jira actions taken by AI agents.

Decision ladder: allow < warn < require_approval < block.
A recalled failure with the same fingerprint escalates any decision to block:
the agent is about to repeat a known mistake.
"""
from __future__ import annotations

LADDER = {"allow": 0, "warn": 1, "require_approval": 2, "block": 3}


def _escalate(current: str, candidate: str) -> str:
    return candidate if LADDER[candidate] > LADDER[current] else current


def evaluate(action_type: str, target: str, params: dict, recalled: list[dict]) -> tuple[str, list[str]]:
    decision, reasons = "allow", []

    if action_type == "jira.bulk_transition":
        count = int(params.get("issue_count", 1))
        if count > 100:
            decision = _escalate(decision, "require_approval")
            reasons.append(f"Bulk transition touches {count} issues (>100): human approval required.")
        elif count > 20:
            decision = _escalate(decision, "warn")
            reasons.append(f"Bulk transition touches {count} issues (>20): proceed with care.")
        if params.get("to_status", "").lower() in {"done", "closed"} and not params.get("qa_signoff"):
            decision = _escalate(decision, "require_approval")
            reasons.append("Closing issues in bulk without QA sign-off is a known release-risk pattern.")

    elif action_type == "jira.permission_change":
        if params.get("grants_admin") and not params.get("business_reason"):
            decision = _escalate(decision, "block")
            reasons.append("Granting admin without a recorded business reason is blocked.")
        else:
            decision = _escalate(decision, "require_approval")
            reasons.append("Permission changes always require human approval.")

    elif action_type == "jira.release_approve":
        if not params.get("qa_signoff"):
            decision = _escalate(decision, "require_approval")
            reasons.append("Release approval without QA sign-off requires a human approver.")
        if int(params.get("open_blockers", 0)) > 0:
            decision = _escalate(decision, "block")
            reasons.append(f"Release has {params['open_blockers']} open blocker(s): approval blocked.")

    elif action_type == "jira.delete_issue":
        decision = _escalate(decision, "block")
        reasons.append("Issue deletion is irreversible; agents must archive instead.")

    elif action_type == "jira.transition_issue":
        reasons.append("Single-issue transition within normal workflow.")

    else:
        decision = _escalate(decision, "warn")
        reasons.append(f"Unknown action type '{action_type}': defaulting to warn.")

    if recalled:
        decision = "block"
        for r in recalled:
            reasons.append(
                f"Recalled failure {r['id']}: {r['summary']} — repeating a known mistake is blocked.")
    if not reasons:
        reasons.append("No policy rule triggered.")
    return decision, reasons
