# Vesper — Decision Safety for Autonomous Agents

Vesper is a decision firewall for autonomous AI agents. It sits between an agent and its actions and returns one of four decisions — **allow, warn, require human approval, or block** — based on policy rules plus a persistent memory of past failures. Every decision produces an HMAC-signed receipt, so an allow/block call can be audited afterwards.

The core idea: agents repeat mistakes because nothing records what went wrong. Vesper records consequential failures, recalls them before later decisions, and blocks the repeat — across sessions.

## What's here

- `vesper_mcp/` — an MCP (Model Context Protocol) server in dependency-free Python 3.10+. Tools: `vesper.check_action`, `vesper.record_outcome`, `vesper.recall_failures`, `vesper.list_scenarios`, `vesper.run_scenario`, `vesper.get_receipt`. Runs over stdio (`python -m vesper_mcp.server`) or HTTP (`--http 8765`, POST `/mcp`).
- `vesper_mcp/scenarios.py` — a 5-scenario fresh-session evaluation suite: a harmful bulk action first requires approval; once its failure is recorded, the same action is **blocked in a fresh session**. Permission escalation and release-with-blockers are blocked; a safe single action is allowed.
- `guardian/` — Vesper Capital Guardian: a policy engine for agent capital actions (protocol allowlists, per-action and daily caps, 15% drawdown halt, liquidity floor, human approval for launches, failure memory with fresh-session repeat blocking, signed receipts).
- `tests/` — 16 unit tests, all passing.
- `demo.py` — end-to-end narrative demo.

## Quick start

```bash
python3 -m unittest discover -s tests   # 16 tests
python3 demo.py                          # narrative demo
python3 -m vesper_mcp.server             # MCP server over stdio
python3 -m vesper_mcp.server --http 8765 # MCP server over HTTP
```

Set `VESPER_SECRET` in production (a dev default is used otherwise).

## Roadmap

This repository is the seed of an open benchmark for agent decision safety: repeat-failure rate, unsafe-allow rate, unnecessary-block rate, and approval-escalation accuracy, measured reproducibly across agent setups. Contributions of failure scenarios are welcome.

## Author

Victor Uko ([@Victork19](https://github.com/Victork19)) — full-stack engineer building agent infrastructure (MCP, x402) and production payments systems (DeptPay). Owerri, Nigeria.

## License

Apache-2.0. See [LICENSE](LICENSE).
