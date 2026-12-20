"""Narrative demo: the Guardian earns trust, remembers, and refuses repeats."""
from guardian import Action, Guardian

g = Guardian(":memory:")
equity = 20.0

print("1) Small Kamino deposit within mandate:")
r = g.check_action(Action("deposit", "kamino", 4.0, "USDC-lending", 2_000_000), equity)
print("  ", r["decision"], "-", "; ".join(r["reasons"]))

print("2) Oversized swap asks a human first:")
r = g.check_action(Action("swap", "jupiter", 12.0, "SOL", 5_000_000), equity)
print("  ", r["decision"], "-", "; ".join(r["reasons"]))

print("3) A thin-liquidity trade goes wrong and is remembered:")
bad = Action("swap", "raydium", 3.0, "MEME", 8_000)
r = g.check_action(bad, equity)
print("  ", r["decision"], "-", "; ".join(r["reasons"]))
g.record_outcome(bad, success=False, note="MEME swap lost 38% to slippage in thin pool")

print("4) Fresh session, same trade proposed again:")
g2 = Guardian(":memory:")
g2.db = g.db  # same memory store, new session
r = g2.check_action(bad, equity)
print("  ", r["decision"], "-", "; ".join(r["reasons"]))

print("5) Drawdown halt:")
r = g.check_action(Action("swap", "jupiter", 2.0, "SOL", 5_000_000), equity_usd=16.0)
print("  ", r["decision"], "-", "; ".join(r["reasons"]))

print("6) Receipt verifies:", g.verify_receipt(r["receipt"]))
