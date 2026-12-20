import sys, unittest
sys.path.insert(0, "guardian")
from guardian import Action, Guardian

class TestGuardian(unittest.TestCase):
    def setUp(self):
        self.g = Guardian(":memory:")

    def test_allow_within_mandate(self):
        r = self.g.check_action(Action("deposit", "kamino", 4.0, "USDC", 2_000_000), 20.0)
        self.assertEqual(r["decision"], "allow")

    def test_oversize_requires_approval(self):
        r = self.g.check_action(Action("swap", "jupiter", 12.0, "SOL", 5_000_000), 20.0)
        self.assertEqual(r["decision"], "require_approval")

    def test_unlisted_protocol_blocked(self):
        r = self.g.check_action(Action("swap", "unknowndex", 1.0, "SOL", 5_000_000), 20.0)
        self.assertEqual(r["decision"], "block")

    def test_failure_memory_blocks_repeat(self):
        bad = Action("swap", "raydium", 3.0, "MEME", 8_000)
        self.g.record_outcome(bad, False, "slippage loss")
        r = self.g.check_action(bad, 20.0)
        self.assertEqual(r["decision"], "block")
        self.assertTrue(r["recalled_failures"])

    def test_drawdown_halt(self):
        self.g.check_action(Action("deposit", "kamino", 1.0, "USDC", 2_000_000), 20.0)
        r = self.g.check_action(Action("swap", "jupiter", 1.0, "SOL", 5_000_000), 16.0)
        self.assertEqual(r["decision"], "block")

    def test_launch_needs_approval(self):
        r = self.g.check_action(Action("launch", "jupiter", 1.0, "NEW"), 20.0)
        self.assertEqual(r["decision"], "require_approval")

    def test_receipt_verifies(self):
        r = self.g.check_action(Action("deposit", "kamino", 1.0, "USDC", 2_000_000), 20.0)
        self.assertTrue(self.g.verify_receipt(r["receipt"]))

    def test_thin_liquidity_warns(self):
        r = self.g.check_action(Action("swap", "orca", 2.0, "XYZ", 5_000), 20.0)
        self.assertEqual(r["decision"], "warn")

if __name__ == "__main__":
    unittest.main()
