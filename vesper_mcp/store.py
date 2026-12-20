"""Persistent failure memory + signed decision receipts (SQLite, stdlib only)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid

SECRET = os.environ.get("VESPER_SECRET", "vesper-dev-secret-change-me").encode()


def fingerprint(action_type: str, target: str, params: dict) -> str:
    """Stable fingerprint of a consequential action, so repeats can be recalled."""
    keys = sorted(params.keys())
    material = json.dumps(
        {"type": action_type, "target": target, "keys": keys,
         "scale": params.get("issue_count") or params.get("count") or 1},
        sort_keys=True,
    )
    return hashlib.sha256(material.encode()).hexdigest()[:24]


def sign(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True).encode()
    return hmac.new(SECRET, body, hashlib.sha256).hexdigest()


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS failures (
                id TEXT PRIMARY KEY, fingerprint TEXT, action_type TEXT,
                target TEXT, summary TEXT, severity TEXT, created_at REAL
            );
            CREATE TABLE IF NOT EXISTS receipts (
                id TEXT PRIMARY KEY, fingerprint TEXT, action_type TEXT,
                target TEXT, decision TEXT, reasons TEXT, recalled TEXT,
                signature TEXT, created_at REAL
            );
            """
        )

    def record_failure(self, action_type: str, target: str, params: dict,
                       summary: str, severity: str = "high") -> dict:
        fp = fingerprint(action_type, target, params)
        row = {"id": uuid.uuid4().hex[:12], "fingerprint": fp,
               "action_type": action_type, "target": target,
               "summary": summary, "severity": severity, "created_at": time.time()}
        self.db.execute(
            "INSERT INTO failures VALUES (:id,:fingerprint,:action_type,:target,:summary,:severity,:created_at)",
            row)
        self.db.commit()
        return row

    def recall(self, action_type: str, target: str, params: dict) -> list[dict]:
        fp = fingerprint(action_type, target, params)
        rows = self.db.execute(
            "SELECT * FROM failures WHERE fingerprint=? OR (action_type=? AND target=?) ORDER BY created_at DESC",
            (fp, action_type, target)).fetchall()
        return [dict(r) for r in rows]

    def issue_receipt(self, action_type: str, target: str, params: dict,
                      decision: str, reasons: list[str], recalled: list[dict]) -> dict:
        fp = fingerprint(action_type, target, params)
        payload = {"fingerprint": fp, "action_type": action_type, "target": target,
                   "decision": decision, "reasons": reasons,
                   "recalled_failure_ids": [r["id"] for r in recalled]}
        receipt = {"id": uuid.uuid4().hex[:12], **payload,
                   "signature": sign(payload), "created_at": time.time()}
        self.db.execute(
            "INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?,?)",
            (receipt["id"], fp, action_type, target, decision,
             json.dumps(reasons), json.dumps(payload["recalled_failure_ids"]),
             receipt["signature"], receipt["created_at"]))
        self.db.commit()
        return receipt

    def verify_receipt(self, receipt_id: str) -> dict:
        row = self.db.execute("SELECT * FROM receipts WHERE id=?", (receipt_id,)).fetchone()
        if not row:
            return {"found": False}
        payload = {"fingerprint": row["fingerprint"], "action_type": row["action_type"],
                   "target": row["target"], "decision": row["decision"],
                   "reasons": json.loads(row["reasons"]),
                   "recalled_failure_ids": json.loads(row["recalled"])}
        return {"found": True, "valid": hmac.compare_digest(sign(payload), row["signature"]),
                "receipt": dict(row)}
