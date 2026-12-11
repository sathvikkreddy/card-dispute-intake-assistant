import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from flows.amount.flow import handle_turn


class IncorrectAmountFlowTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage_dir = Path(directory.name)

    def turn(self, message, state=None, customer_id="CUST001"):
        result = handle_turn(message, state or {}, customer_id=customer_id, storage_dir=self.storage_dir)
        self.assertEqual(set(result), {"reply", "state", "status", "case_id"})
        self.assertIn(result["status"], {"collecting", "awaiting_confirmation", "completed", "cancelled"})
        self.assertEqual(json.loads(json.dumps(result["state"])), result["state"])
        return result

    def cases(self):
        return sorted(self.storage_dir.glob("AMOUNT-*.json"))

    def test_s3_initial_sentence_saves_correct_discrepancy(self):
        draft = self.turn("I agreed to ₹1,500 but was charged ₹1,800.")
        self.assertEqual(draft["status"], "awaiting_confirmation")
        self.assertIn("TXN30001", draft["reply"])
        self.assertIn("Posted amount: INR 1,800.00", draft["reply"])
        self.assertIn("Claimed/agreed amount: INR 1,500.00", draft["reply"])
        self.assertIn("Discrepancy: INR 300.00", draft["reply"])
        self.assertEqual(self.cases(), [])

        confirmed = self.turn("confirm", draft["state"])
        self.assertEqual(confirmed["status"], "completed")
        self.assertTrue(confirmed["case_id"].startswith("AMOUNT-"))
        case = json.loads(self.cases()[0].read_text(encoding="utf-8"))
        self.assertEqual(case["transaction"]["id"], "TXN30001")
        self.assertEqual(case["posted_amount"], "1800.00")
        self.assertEqual(case["claimed_amount"], "1500")
        self.assertEqual(case["discrepancy"], "300.00")

    def test_s4_correction_regenerates_and_requires_fresh_confirmation(self):
        draft = self.turn("I agreed to ₹1,500 but was charged ₹1,800.")
        corrected = self.turn("Actually, I agreed to ₹1,600.", draft["state"])
        self.assertEqual(corrected["status"], "awaiting_confirmation")
        self.assertIn("TXN30001", corrected["reply"])
        self.assertIn("Claimed/agreed amount: INR 1,600.00", corrected["reply"])
        self.assertIn("Discrepancy: INR 200.00", corrected["reply"])
        self.assertNotIn("300.00", corrected["reply"])
        self.assertEqual(self.cases(), [])

        confirmed = self.turn("confirm", corrected["state"])
        self.assertEqual(confirmed["status"], "completed")
        (case_path,) = self.cases()
        case = json.loads(case_path.read_text(encoding="utf-8"))
        self.assertEqual(case["transaction"]["id"], "TXN30001")
        self.assertEqual(case["claimed_amount"], "1600")
        self.assertEqual(case["discrepancy"], "200.00")

    def test_confirmation_correction_and_repeat_save(self):
        draft = self.turn("TXN30001", {"customer_id": "CUST001", "status": "collecting", "step": "charge"})
        self.assertIn("What amount did you agree", draft["reply"])
        revised = self.turn("I agreed to 1500", draft["state"])
        confirmed = self.turn("confirm", revised["state"])
        repeated = self.turn("confirm", confirmed["state"])
        self.assertEqual(repeated["case_id"], confirmed["case_id"])
        self.assertEqual(len(self.cases()), 1)

    def test_invalid_amount_and_cancellation(self):
        opened = self.turn("TXN30001")
        invalid = self.turn("not a valid amount", opened["state"])
        self.assertIn("valid amount", invalid["reply"])
        cancelled = self.turn("cancel", invalid["state"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.cases(), [])

    def test_foreign_and_unknown_transaction_are_rejected(self):
        unknown = self.turn("TXN39999")
        foreign = self.turn("TXN30003", unknown["state"])
        self.assertIn("couldn't find", unknown["reply"])
        self.assertIn("couldn't find", foreign["reply"])
        self.assertEqual(self.cases(), [])

    def test_concurrent_confirmation_saves_once(self):
        draft = self.turn("I agreed to 1500 but was charged 1800.")
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.turn, "confirm", draft["state"])
            second = executor.submit(self.turn, "confirm", draft["state"])
            case_id = first.result()["case_id"]
            self.assertEqual(case_id, second.result()["case_id"])
        self.assertEqual(len(self.cases()), 1)


if __name__ == "__main__":
    unittest.main()
