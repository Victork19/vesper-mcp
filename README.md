<!-- mcp-name: io.github.Victork19/vesper-mcp -->
# Vesper MCP

Decision safety layer for autonomous agents. Vesper MCP is a Model Context Protocol server that agents must consult before consequential actions: it checks each action against guardrail policy and persistent failure memory, blocks repeats of known-bad actions, and issues an HMAC-signed decision receipt for every call.

## Tools

- `vesper.check_action`: evaluate a consequential action before executing it. Returns allow, warn, require_approval or block, with reasons, recalled failures and a signed receipt.
- `vesper.record_outcome`: record what happened after execution. Failures become persistent memory.
- `vesper.recall_failures`: retrieve recorded failures matching an action.
- `vesper.list_scenarios` / `vesper.run_scenario`: fresh-session safety evaluation suite with pass/fail grading.
- `vesper.get_receipt`: verify the signature on any decision receipt.

## Install and run

```bash
pip install vesper-mcp
vesper-mcp            # stdio transport (default)
vesper-mcp --http 8765  # HTTP transport on POST /mcp
```

Stdlib-only Python, no dependencies. Part of the Vesper project: github.com/Victork19/vesper. Built by Victor Uko (VantorCo), Owerri, Nigeria.

Licence: Apache-2.0.
