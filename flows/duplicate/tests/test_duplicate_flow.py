"""Unit and scenario tests for the Duplicate Charge dispute flow (M2)."""

import json
import tempfile
import unittest
from pathlib import Path

from flows.duplicate.flow import handle_turn


class TestDuplicateChargeFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_path = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _saved_cases(self) -> list[dict]:
        cases_file = self.storage_path / "duplicate_cases.json"
        if not cases_file.is_file():
            return []
        return json.loads(cases_file.read_text(encoding="utf-8"))

    def test_s2_happy_path_duplicate_cafe_charge(self) -> None:
        """S2: Start with 'The café charged me twice.', select two distinct records, confirm, and verify roles."""
        state: dict = {}

        r1 = handle_turn("The café charged me twice.", state, customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r1["status"], "collecting")
        self.assertIsNone(r1["case_id"])
        self.assertIn("TXN2001", r1["reply"])
        self.assertIn("TXN2002", r1["reply"])
        self.assertIn("TXN2003", r1["reply"])

        r2 = handle_turn("TXN2001 and TXN2002", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r2["status"], "collecting")
        self.assertIn("TXN2001", r2["reply"])
        self.assertIn("TXN2002", r2["reply"])

        r3 = handle_turn("Dispute TXN2002", r2["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r3["status"], "collecting")

        r4 = handle_turn(
            "I tapped my card once at Blue Tokai Cafe and got billed twice.",
            r3["state"],
            customer_id="CUST001",
            storage_dir=self.storage_path,
        )
        self.assertEqual(r4["status"], "awaiting_confirmation")
        self.assertIn("TXN2001", r4["reply"])
        self.assertIn("TXN2002", r4["reply"])

        r5 = handle_turn("confirm", r4["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r5["status"], "completed")
        self.assertIsNotNone(r5["case_id"])
        self.assertIn("duplicate", r5["case_id"].lower())

        cases = self._saved_cases()
        self.assertEqual(len(cases), 1)
        saved = cases[0]
        self.assertEqual(saved["case_id"], r5["case_id"])
        self.assertEqual(saved["status"], "PENDING_REVIEW")
        self.assertEqual(saved["original_transaction_id"], "TXN2001")
        self.assertEqual(saved["disputed_transaction_id"], "TXN2002")
        roles = {t["transaction_id"]: t["role"] for t in saved["transactions"]}
        self.assertEqual(roles["TXN2001"], "ORIGINAL_CHARGE")
        self.assertEqual(roles["TXN2002"], "DUPLICATE_DISPUTED")

    def test_e2_selecting_same_charge_twice_rejected_and_retains_first(self) -> None:
        """E2: Selecting the same charge twice prompts for a different second charge and saves no case."""
        state: dict = {}

        r1 = handle_turn("The café charged me twice.", state, customer_id="CUST001", storage_dir=self.storage_path)
        # First provide TXN2001 alone -> retained
        r2 = handle_turn("TXN2001", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r2["status"], "collecting")
        self.assertEqual(r2["state"]["first_txn_id"], "TXN2001")

        # Now provide TXN2001 again -> rejected, asks for a different second charge
        r3 = handle_turn("TXN2001", r2["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r3["status"], "collecting")
        self.assertIsNone(r3["case_id"])
        self.assertIn("different", r3["reply"].lower())
        self.assertEqual(r3["state"]["first_txn_id"], "TXN2001")
        self.assertEqual(self._saved_cases(), [])

        # Also verify entering the same ID twice in a single message is rejected
        r_single = handle_turn("TXN2002 and TXN2002", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r_single["status"], "collecting")
        self.assertIsNone(r_single["case_id"])
        self.assertIn("twice", r_single["reply"].lower())
        self.assertEqual(self._saved_cases(), [])

    def test_correction_and_idempotent_confirmation(self) -> None:
        """Correction at draft review updates disputed charge; repeat confirmation returns same case_id."""
        r1 = handle_turn("Blue Tokai Cafe charged me twice", {}, customer_id="CUST001", storage_dir=self.storage_path)
        r2 = handle_turn("TXN2001 and TXN2002", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        r3 = handle_turn("TXN2002", r2["state"], customer_id="CUST001", storage_dir=self.storage_path)
        r4 = handle_turn("Duplicate swipe at counter", r3["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r4["status"], "awaiting_confirmation")

        # Correct disputed charge to TXN2001
        r5 = handle_turn("Actually dispute TXN2001", r4["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r5["status"], "awaiting_confirmation")
        self.assertEqual(r5["state"]["disputed_txn_id"], "TXN2001")
        self.assertEqual(r5["state"]["original_txn_id"], "TXN2002")

        # Confirm twice
        r6 = handle_turn("yes", r5["state"], customer_id="CUST001", storage_dir=self.storage_path)
        r7 = handle_turn("confirm", r6["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r6["case_id"], r7["case_id"])
        self.assertEqual(len(self._saved_cases()), 1)

    def test_cancellation_leaves_no_saved_case(self) -> None:
        """Cancelling mid-flow transitions to cancelled and persists nothing."""
        r1 = handle_turn("The café charged me twice.", {}, customer_id="CUST001", storage_dir=self.storage_path)
        r2 = handle_turn("cancel", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r2["status"], "cancelled")
        self.assertIsNone(r2["case_id"])
        self.assertEqual(self._saved_cases(), [])

    def test_customer_isolation(self) -> None:
        """CUST001 cannot select CUST002's transactions."""
        r1 = handle_turn("The café charged me twice.", {}, customer_id="CUST001", storage_dir=self.storage_path)
        r2 = handle_turn("TXN2005 and TXN2006", r1["state"], customer_id="CUST001", storage_dir=self.storage_path)
        self.assertEqual(r2["status"], "collecting")
        self.assertIn("not found", r2["reply"].lower())
        self.assertEqual(self._saved_cases(), [])


if __name__ == "__main__":
    unittest.main()
