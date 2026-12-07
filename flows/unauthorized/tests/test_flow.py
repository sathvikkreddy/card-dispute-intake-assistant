import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from flows.unauthorized.flow import handle_turn


class UnauthorizedFlowTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage_dir = Path(directory.name)

    def turn(self, message, state=None, customer_id="CUST001"):
        return handle_turn(message, state or {}, customer_id=customer_id, storage_dir=self.storage_dir)

    def cases(self):
        return list(self.storage_dir.glob("UNAUTHORIZED-*.json"))

    def draft(self):
        charge = self.turn("I don't recognize TXN10001.")
        return self.turn("I did not shop at this merchant.", charge["state"])

    def test_s1_confirm_save_and_retrieve(self):
        draft = self.draft()
        self.assertEqual(draft["status"], "awaiting_confirmation")
        self.assertIsNone(draft["case_id"])
        self.assertIn("TXN10001 · Metro Market · INR 1,250.00 · 2026-11-20", draft["reply"])
        self.assertEqual(self.cases(), [])

        confirmed = self.turn("Confirm.", draft["state"])
        self.assertEqual(confirmed["status"], "completed")
        self.assertIn("PENDING_REVIEW", confirmed["reply"])
        case_ref = confirmed["case_id"]
        self.assertTrue(case_ref.startswith("UNAUTHORIZED-"))
        self.assertEqual(len(self.cases()), 1)
        case = json.loads(self.cases()[0].read_text(encoding="utf-8"))
        self.assertEqual(case["case_id"], case_ref)
        self.assertEqual(case["customer_id"], "CUST001")
        self.assertEqual(case["transaction"]["id"], "TXN10001")
        self.assertEqual(case["reason"], "unauthorized_charge")
        self.assertEqual(case["description"], "I did not shop at this merchant.")
        self.assertEqual(case["status"], "PENDING_REVIEW")

        lookup = self.turn(f"Look up {case_ref.lower()}")
        self.assertEqual(lookup["case_id"], case_ref)
        self.assertEqual(lookup["reply"], confirmed["reply"])
        self.assertEqual(self.turn("confirm", confirmed["state"])["case_id"], case_ref)
        denied = self.turn(case_ref, customer_id="CUST002")
        self.assertIsNone(denied["case_id"])
        self.assertNotIn("Metro Market", denied["reply"])

    def test_e1_unknown_and_other_customers_ids_are_indistinguishable(self):
        unknown = self.turn("I don't recognize TXN99999.")
        foreign = self.turn("I don't recognize TXN20001.", unknown["state"])
        self.assertIn("Enter its transaction ID", unknown["reply"])
        self.assertEqual(unknown, foreign)
        self.assertEqual(foreign["status"], "collecting")
        self.assertEqual(self.cases(), [])

    def test_merchant_and_amount_lookup_and_ambiguity(self):
        unique = self.turn("I don't recognize Metro Market for ₹1,250.00.")
        self.assertIn("TXN10001", unique["reply"])
        ambiguous = self.turn("Cafe Cedar ₹450")
        self.assertIn("TXN10002", ambiguous["reply"])
        self.assertIn("TXN10003", ambiguous["reply"])
        invalid = self.turn("TXN20001", ambiguous["state"])
        self.assertNotIn("Harbor Books", invalid["reply"])
        selected = self.turn("TXN10003", invalid["state"])
        self.assertIn("2026-11-23", selected["reply"])
        draft = self.turn("I was away that day.", selected["state"])
        self.assertIn("TXN10003", draft["reply"])
        self.assertEqual(self.cases(), [])

    def test_correction_requires_new_confirmation(self):
        original = self.draft()
        editing = self.turn("change description", original["state"])
        early = self.turn("confirm", editing["state"])
        self.assertEqual(early["status"], "collecting")
        corrected = self.turn("I was travelling.", early["state"])
        self.assertIn("Description: I was travelling.", corrected["reply"])
        self.assertNotIn("I did not shop", corrected["reply"])
        self.assertEqual(self.cases(), [])
        self.turn("confirm", corrected["state"])
        self.assertEqual(
            json.loads(self.cases()[0].read_text(encoding="utf-8"))["description"],
            "I was travelling.",
        )

    def test_charge_correction_and_cancellation_leave_no_case(self):
        draft = self.draft()
        editing = self.turn("change charge", draft["state"])
        selected = self.turn("TXN10002", editing["state"])
        revised = self.turn("I was at home.", selected["state"])
        self.assertIn("TXN10002", revised["reply"])
        cancelled = self.turn("cancel", revised["state"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.turn("confirm", cancelled["state"])["status"], "cancelled")
        self.assertEqual(self.cases(), [])

    def test_duplicate_concurrent_confirmations_save_once(self):
        draft = self.draft()
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.turn, "confirm", draft["state"])
            second = executor.submit(self.turn, "confirm", draft["state"])
            self.assertEqual(first.result()["case_id"], second.result()["case_id"])
        self.assertEqual(len(self.cases()), 1)

    def test_switching_customers_discards_the_previous_draft(self):
        draft = self.draft()
        switched = self.turn("confirm", draft["state"], customer_id="CUST002")
        self.assertEqual(switched["status"], "collecting")
        self.assertNotIn("Metro Market", switched["reply"])
        self.assertEqual(self.cases(), [])


if __name__ == "__main__":
    unittest.main()
