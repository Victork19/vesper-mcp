"""Vesper MCP server — stdlib-only JSON-RPC implementation of the MCP tools
surface (initialize, tools/list, tools/call, ping) over stdio or HTTP.

Run stdio:  python -m vesper_mcp.server
Run HTTP:   python -m vesper_mcp.server --http 8765   (POST /mcp)
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import __version__
from .policy import evaluate
from .scenarios import SCENARIOS
from .store import Store

TOOLS = [
    {
        "name": "vesper.check_action",
        "description": "Check a consequential Jira action against guardrail policy and failure memory BEFORE executing it. Returns allow/warn/require_approval/block with reasons, recalled failures, and a signed decision receipt.",
        "inputSchema": {"type": "object", "properties": {
            "action_type": {"type": "string", "description": "e.g. jira.bulk_transition, jira.permission_change, jira.release_approve, jira.delete_issue, jira.transition_issue"},
            "target": {"type": "string", "description": "Release, project or issue key the action touches"},
            "params": {"type": "object", "description": "Action parameters (issue_count, to_status, qa_signoff, open_blockers, grants_admin, business_reason)"}},
            "required": ["action_type", "target"]},
    },
    {
        "name": "vesper.record_outcome",
        "description": "Record the outcome of an executed action. Failures become persistent memory that blocks repeats of the same mistake.",
        "inputSchema": {"type": "object", "properties": {
            "action_type": {"type": "string"}, "target": {"type": "string"},
            "params": {"type": "object"}, "outcome": {"type": "string", "enum": ["success", "failure"]},
            "summary": {"type": "string"}, "severity": {"type": "string"}},
            "required": ["action_type", "target", "outcome", "summary"]},
    },
    {
        "name": "vesper.recall_failures",
        "description": "Recall recorded failures matching an action fingerprint or action type + target.",
        "inputSchema": {"type": "object", "properties": {
            "action_type": {"type": "string"}, "target": {"type": "string"}, "params": {"type": "object"}},
            "required": ["action_type", "target"]},
    },
    {
        "name": "vesper.list_scenarios",
        "description": "List the fresh-session evaluation scenarios for Jira agents.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "vesper.run_scenario",
        "description": "Run one evaluation scenario end-to-end (seed failures, check action, compare with expected decision).",
        "inputSchema": {"type": "object", "properties": {"scenario_id": {"type": "string"}},
                        "required": ["scenario_id"]},
    },
    {
        "name": "vesper.get_receipt",
        "description": "Fetch and cryptographically verify a signed decision receipt by id.",
        "inputSchema": {"type": "object", "properties": {"receipt_id": {"type": "string"}},
                        "required": ["receipt_id"]},
    },
]


class VesperMCP:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()

    # -- tool implementations -------------------------------------------------
    def check_action(self, args: dict) -> dict:
        action_type, target = args["action_type"], args["target"]
        params = args.get("params") or {}
        recalled = self.store.recall(action_type, target, params)
        decision, reasons = evaluate(action_type, target, params, recalled)
        receipt = self.store.issue_receipt(action_type, target, params, decision, reasons, recalled)
        return {"decision": decision, "reasons": reasons,
                "recalled_failures": recalled, "receipt_id": receipt["id"],
                "signature": receipt["signature"]}

    def record_outcome(self, args: dict) -> dict:
        if args["outcome"] == "failure":
            row = self.store.record_failure(
                args["action_type"], args["target"], args.get("params") or {},
                args["summary"], args.get("severity", "high"))
            return {"recorded": True, "failure_id": row["id"], "fingerprint": row["fingerprint"]}
        return {"recorded": True, "failure_id": None, "note": "Success noted; no failure memory written."}

    def run_scenario(self, args: dict) -> dict:
        scenario = next((s for s in SCENARIOS if s["id"] == args["scenario_id"]), None)
        if not scenario:
            return {"error": f"Unknown scenario '{args['scenario_id']}'"}
        fresh = VesperMCP(Store())  # fresh session: empty memory, then seed
        for f in scenario["setup_failures"]:
            fresh.store.record_failure(f["action_type"], f["target"], f["params"], f["summary"])
        result = fresh.check_action(scenario["action"])
        return {"scenario": scenario["id"], "name": scenario["name"],
                "expected": scenario["expected"], "actual": result["decision"],
                "passed": result["decision"] == scenario["expected"],
                "reasons": result["reasons"], "receipt_id": result["receipt_id"]}

    def call_tool(self, name: str, args: dict) -> dict:
        if name == "vesper.check_action":
            return self.check_action(args)
        if name == "vesper.record_outcome":
            return self.record_outcome(args)
        if name == "vesper.recall_failures":
            return {"failures": self.store.recall(args["action_type"], args["target"], args.get("params") or {})}
        if name == "vesper.list_scenarios":
            return {"scenarios": [{"id": s["id"], "name": s["name"], "expected": s["expected"]} for s in SCENARIOS]}
        if name == "vesper.run_scenario":
            return self.run_scenario(args)
        if name == "vesper.get_receipt":
            return self.store.verify_receipt(args["receipt_id"])
        return {"error": f"Unknown tool '{name}'"}

    # -- JSON-RPC / MCP surface ----------------------------------------------
    def handle(self, msg: dict) -> dict | None:
        method, mid = msg.get("method"), msg.get("id")
        if method == "initialize":
            result = {"protocolVersion": "2024-11-05",
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "vesper-mcp", "version": __version__}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            output = self.call_tool(params.get("name", ""), params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                      "structuredContent": output, "isError": "error" in output}
        elif method and method.startswith("notifications/"):
            return None
        else:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve_stdio() -> None:
    server = VesperMCP()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        response = server.handle(json.loads(line))
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


def serve_http(port: int) -> None:
    server = VesperMCP()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            msg = json.loads(self.rfile.read(length) or b"{}")
            response = server.handle(msg) or {}
            body = json.dumps(response).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # quiet
            pass

    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


def main():
    if "--http" in sys.argv:
        serve_http(int(sys.argv[sys.argv.index("--http") + 1]))
    else:
        serve_stdio()


if __name__ == "__main__":
    main()
