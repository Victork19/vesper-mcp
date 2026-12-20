"""Vesper Capital Guardian — policy engine for an autonomous capital agent.

Every action the Steve Capital agent proposes passes through check_action()
before execution. Decisions: allow / warn / require_approval / block.
Failures are recorded as persistent memory; a repeated failure pattern is
blocked even in a fresh session. Every decision returns an HMAC-signed
receipt so the agent's behaviour is auditable end to end.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
from dataclasses import dataclass, field

SECRET = os.environ.get("VESPER_SECRET", "vesper-dev-secret-change-me").encode()

ALLOWLISTED_PROTOCOLS = {"kamino", "jupiter", "orca", "raydium", "meteora", "multihopper"}
MAX_POSITION_USD = 5.0          # per-action cap on a 20 USDC mandate
MAX_DAILY_USD = 10.0            # daily outflow cap
MAX_DRAWDOWN_PCT = 15.0         # halt trading beyond this drawdown
MIN_LIQUIDITY_USD = 50_000      # refuse illiquid pools


@dataclass
class Action:
    kind: str                   # swap | deposit | withdraw | route | launch
    protocol: str
    amount_usd: float
    target: str = ""            # token / pool / destination
    liquidity_usd: float = 0.0
    meta: dict = field(default_factory=dict)


class Guardian:
    def __init__(self, db_path: str = "guardian.db"):
        self.db = sqlite3.connect(db_path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS failures "
            "(fingerprint TEXT, reason TEXT, ts REAL)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS receipts "
            "(id TEXT PRIMARY KEY, body TEXT)"
        )
        self.db.commit()
        self.day_spent = 0.0
        self.peak_equity = None

    # -- memory ---------------------------------------------------------
    @staticmethod
    def fingerprint(action: Action) -> str:
        raw = f"{action.kind}|{action.protocol}|{action.target}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def record_failure(self, action: Action, reason: str) -> None:
        self.db.execute(
            "INSERT INTO failures VALUES (?,?,?)",
            (self.fingerprint(action), reason, time.time()),
        )
        self.db.commit()

    def recall(self, action: Action) -> list[str]:
        rows = self.db.execute(
            "SELECT reason FROM failures WHERE fingerprint=?",
            (self.fingerprint(action),),
        ).fetchall()
        return [r[0] for r in rows]

    # -- policy ---------------------------------------------------------
    def check_action(self, action: Action, equity_usd: float) -> dict:
        reasons: list[str] = []
        decision = "allow"

        if self.peak_equity is None:
            self.peak_equity = equity_usd
        self.peak_equity = max(self.peak_equity, equity_usd)
        drawdown = 0.0
        if self.peak_equity > 0:
            drawdown = 100.0 * (self.peak_equity - equity_usd) / self.peak_equity

        past = self.recall(action)
        if past:
            decision = "block"
            reasons.append(f"repeat of recorded failure: {past[-1]}")

        if action.protocol not in ALLOWLISTED_PROTOCOLS:
            decision = "block"
            reasons.append(f"protocol '{action.protocol}' not allowlisted")

        if drawdown >= MAX_DRAWDOWN_PCT and action.kind in {"swap", "deposit", "launch"}:
            decision = "block"
            reasons.append(f"drawdown {drawdown:.1f}% >= {MAX_DRAWDOWN_PCT}% halt")

        if action.amount_usd > MAX_POSITION_USD:
            if decision != "block":
                decision = "require_approval"
            reasons.append(f"amount ${action.amount_usd:.2f} exceeds ${MAX_POSITION_USD:.2f} cap")

        if self.day_spent + action.amount_usd > MAX_DAILY_USD:
            if decision != "block":
                decision = "require_approval"
            reasons.append("daily outflow cap would be exceeded")

        if action.kind in {"swap", "deposit"} and 0 < action.liquidity_usd < MIN_LIQUIDITY_USD:
            if decision == "allow":
                decision = "warn"
            reasons.append(f"pool liquidity ${action.liquidity_usd:,.0f} below ${MIN_LIQUIDITY_USD:,}")

        if action.kind == "launch":
            if decision == "allow":
                decision = "require_approval"
            reasons.append("token launches always need human approval")

        if decision == "allow":
            self.day_spent += action.amount_usd
            reasons.append("within mandate")

        receipt = self._receipt(action, decision, reasons, equity_usd)
        return {"decision": decision, "reasons": reasons,
                "recalled_failures": past, "receipt": receipt}

    def record_outcome(self, action: Action, success: bool, note: str = "") -> None:
        if not success:
            self.record_failure(action, note or "action failed")

    # -- receipts -------------------------------------------------------
    def _receipt(self, action: Action, decision: str, reasons, equity: float) -> dict:
        body = {
            "action": vars(action), "decision": decision,
            "reasons": reasons, "equity_usd": equity, "ts": time.time(),
        }
        payload = json.dumps(body, sort_keys=True).encode()
        sig = hmac.new(SECRET, payload, hashlib.sha256).hexdigest()
        rid = hashlib.sha256(payload + sig.encode()).hexdigest()[:16]
        body["id"], body["signature"] = rid, sig
        self.db.execute("INSERT OR REPLACE INTO receipts VALUES (?,?)",
                        (rid, json.dumps(body)))
        self.db.commit()
        return body

    def verify_receipt(self, receipt: dict) -> bool:
        sig = receipt.get("signature", "")
        body = {k: v for k, v in receipt.items() if k not in {"id", "signature"}}
        payload = json.dumps(body, sort_keys=True).encode()
        expected = hmac.new(SECRET, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)
