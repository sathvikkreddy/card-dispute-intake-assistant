import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from flows.fulfillment.flow import handle_turn


class FulfillmentFlowTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage_dir = Path(directory.name)

    def turn(self, message, state=None, customer_id="CUST001"):
        result = handle_turn(message, state or {}, customer_id=customer_id, storage_dir=self.storage_dir)
        self.assertEqual(set(result), {"reply", "state", "status", "case_id"})
        self.assertEqual(json.loads(json.dumps(result["state"])), result["state"])
        self.assertIn(result["status"], {"collecting", "awaiting_confirmation", "completed", "cancelled"})
        return result

    def cases(self):
        return sorted(self.storage_dir.glob("FULFILLMENT-*.json"))

    def saved(self):
        (path,) = self.cases()
        return json.loads(path.read_text(encoding="utf-8"))

    def refund_draft(self):
        opened = self.turn("My refund never arrived.")
        chosen = self.turn("TXN40001", opened["state"])
        return self.turn("2026-11-25", chosen["state"])

    def test_s5_refund_with_guidance_question_midway(self):
        opened = self.turn("My refund never arrived.")
        self.assertEqual(opened["status"], "collecting")
        self.assertIn("Which purchase", opened["reply"])
        self.assertIn("TXN40001", opened["reply"])
        self.assertNotIn("TXN50001", opened["reply"])

        chosen = self.turn("TXN40001", opened["state"])
        self.assertIn("promise the refund", chosen["reply"])

        guidance = self.turn("How long do refunds usually take?", chosen["state"])
        self.assertEqual(guidance["status"], "collecting")
        self.assertIn("GUIDE-REFUND", guidance["reply"])
        self.assertIn("5 to 7 working days", guidance["reply"])
        self.assertTrue(guidance["reply"].endswith(chosen["reply"]), "resumes at the missing date")
        self.assertEqual(guidance["state"]["purchase_id"], "TXN40001")
        self.assertEqual(guidance["state"]["reason"], "refund_not_received")
        self.assertEqual(self.cases(), [])

        draft = self.turn("It was promised by 25 November 2026", guidance["state"])
        self.assertEqual(draft["status"], "awaiting_confirmation")
        self.assertIsNone(draft["case_id"])
        self.assertIn("TXN40001 · Urban Threads · INR 2,499.00 · 2026-11-10", draft["reply"])
        self.assertIn("Reason: Promised refund not received", draft["reply"])
        self.assertIn("Promised refund date: 2026-11-25", draft["reply"])
        self.assertEqual(self.cases(), [])

        confirmed = self.turn("confirm", draft["state"])
        self.assertEqual(confirmed["status"], "completed")
        self.assertTrue(confirmed["case_id"].startswith("FULFILLMENT-"))
        case = self.saved()
        self.assertEqual(case["case_id"], confirmed["case_id"])
        self.assertEqual(case["customer_id"], "CUST001")
        self.assertEqual(case["purchase"]["id"], "TXN40001")
        self.assertEqual(case["reason"], "refund_not_received")
        self.assertEqual(case["promised_refund_date"], "2026-11-25")
        self.assertNotIn("expected_delivery_date", case)
        self.assertEqual(case["guidance_id"], "GUIDE-REFUND")
        self.assertEqual(case["guidance_viewed"], ["GUIDE-REFUND"])
        self.assertEqual(case["status"], "PENDING_REVIEW")

    def test_s6_order_never_arrived_asks_delivery_date_and_retrieves_guidance(self):
        opened = self.turn("My order never arrived.")
        chosen = self.turn("Gadget Bay", opened["state"])
        self.assertIn("expected delivery date", chosen["reply"])
        self.assertNotIn("refund", chosen["reply"].casefold())

        guidance = self.turn("What should I do while I wait?", chosen["state"])
        self.assertIn("GUIDE-DELIVERY", guidance["reply"])
        self.assertNotIn("GUIDE-REFUND", guidance["reply"])
        self.assertTrue(guidance["reply"].endswith(chosen["reply"]))

        draft = self.turn("Dec 1, 2026", guidance["state"])
        self.assertIn("Reason: Goods or services not received", draft["reply"])
        self.assertIn("Expected delivery date: 2026-12-01", draft["reply"])
        self.assertIn("Guidance: Goods or services not received (GUIDE-DELIVERY)", draft["reply"])

        confirmed = self.turn("yes", draft["state"])
        case = self.saved()
        self.assertEqual(case["case_id"], confirmed["case_id"])
        self.assertEqual(case["reason"], "goods_not_received")
        self.assertEqual(case["purchase"]["id"], "TXN40002")
        self.assertEqual(case["expected_delivery_date"], "2026-12-01")
        self.assertNotIn("promised_refund_date", case)
        self.assertEqual(case["guidance_id"], "GUIDE-DELIVERY")

    def test_unknown_and_other_customers_purchase_get_the_same_retry(self):
        opened = self.turn("My refund never arrived.")
        unknown = self.turn("TXN99999", opened["state"])
        foreign = self.turn("TXN50001", opened["state"])
        self.assertIn("couldn't find that purchase", unknown["reply"])
        self.assertEqual(unknown, foreign)
        self.assertNotIn("SkyHop", foreign["reply"])
        self.assertEqual(self.cases(), [])

    def test_ambiguous_merchant_lists_only_matching_purchases(self):
        opened = self.turn("I returned a jacket to Urban Threads but my refund never came.")
        self.assertIn("More than one purchase matched", opened["reply"])
        self.assertIn("TXN40001", opened["reply"])
        self.assertIn("TXN40003", opened["reply"])
        self.assertNotIn("TXN40002", opened["reply"])
        self.assertEqual(opened["state"]["reason"], "refund_not_received")
        chosen = self.turn("TXN40001", opened["state"])
        self.assertIn("promise the refund", chosen["reply"])

    def test_unclear_reason_is_clarified(self):
        opened = self.turn("I have a problem with a purchase.")
        self.assertIn("Reply refund or delivery", opened["reply"])
        clarified = self.turn("delivery", opened["state"])
        self.assertEqual(clarified["state"]["reason"], "goods_not_received")
        self.assertIn("Which purchase", clarified["reply"])

    def test_all_slots_in_one_message_go_straight_to_draft(self):
        draft = self.turn("My refund for TXN40001 was promised on 28/11/2026 and never arrived.")
        self.assertEqual(draft["status"], "awaiting_confirmation")
        self.assertIn("Promised refund date: 2026-11-28", draft["reply"])

    def test_invalid_dates_are_rejected(self):
        opened = self.turn("My refund for TXN40001 never arrived.")
        for text, expected in [
            ("soon, I think", "couldn't read that as a date"),
            ("2026-02-30", "isn't a valid calendar date"),
            ("2026-11-01", "can't be before the purchase date, 2026-11-10"),
            ("2099-01-15", "hasn't passed yet"),
        ]:
            with self.subTest(text=text):
                result = self.turn(text, opened["state"])
                self.assertIn(expected, result["reply"])
                self.assertEqual(result["status"], "collecting")
                self.assertNotIn("date", result["state"])
        self.assertEqual(self.cases(), [])

    def test_date_correction_regenerates_draft_and_requires_fresh_confirmation(self):
        draft = self.refund_draft()
        corrected = self.turn("Actually it was promised for 2026-11-27", draft["state"])
        self.assertEqual(corrected["status"], "awaiting_confirmation")
        self.assertIn("Promised refund date: 2026-11-27", corrected["reply"])
        self.assertNotIn("2026-11-25", corrected["reply"])
        self.assertEqual(self.cases(), [])
        self.turn("confirm", corrected["state"])
        self.assertEqual(self.saved()["promised_refund_date"], "2026-11-27")

    def test_change_commands_return_to_collecting(self):
        draft = self.refund_draft()
        changing = self.turn("change date", draft["state"])
        self.assertEqual(changing["status"], "collecting")
        early = self.turn("confirm", changing["state"])
        self.assertIn("nothing to confirm", early["reply"])
        self.assertEqual(self.cases(), [])

        reason = self.turn("change reason", draft["state"])
        self.assertIn("Reply refund or delivery", reason["reply"])
        delivery = self.turn("delivery", reason["state"])
        self.assertEqual(delivery["state"]["purchase_id"], "TXN40001")
        self.assertIn("expected delivery date", delivery["reply"])

        purchase = self.turn("change purchase", draft["state"])
        self.assertIn("Which purchase", purchase["reply"])
        self.assertEqual(purchase["state"]["reason"], "refund_not_received")

    def test_question_at_review_keeps_the_draft(self):
        draft = self.refund_draft()
        answer = self.turn("When will the refund show up?", draft["state"])
        self.assertEqual(answer["status"], "awaiting_confirmation")
        self.assertIn("GUIDE-REFUND", answer["reply"])
        self.assertEqual(self.turn("confirm", answer["state"])["status"], "completed")

    def test_cancellation_leaves_no_case(self):
        draft = self.refund_draft()
        cancelled = self.turn("cancel", draft["state"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.turn("confirm", cancelled["state"])["status"], "cancelled")
        self.assertEqual(self.cases(), [])

    def test_repeat_and_concurrent_confirmation_save_one_case(self):
        draft = self.refund_draft()
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.turn, "confirm", draft["state"])
            second = executor.submit(self.turn, "confirm", draft["state"])
            case_id = first.result()["case_id"]
            self.assertEqual(case_id, second.result()["case_id"])
        again = self.turn("confirm", first.result()["state"])
        self.assertEqual(again["case_id"], case_id)
        self.assertEqual(len(self.cases()), 1)

    def test_case_lookup_is_scoped_to_the_customer(self):
        confirmed = self.turn("confirm", self.refund_draft()["state"])
        case_id = confirmed["case_id"]
        lookup = self.turn(f"What's the status of {case_id.lower()}?")
        self.assertEqual(lookup["case_id"], case_id)
        self.assertIn("PENDING_REVIEW", lookup["reply"])
        denied = self.turn(case_id, customer_id="CUST002")
        self.assertIsNone(denied["case_id"])
        self.assertNotIn("Urban Threads", denied["reply"])

    def test_switching_customers_discards_the_previous_draft(self):
        draft = self.refund_draft()
        switched = self.turn("confirm", draft["state"], customer_id="CUST002")
        self.assertEqual(switched["status"], "collecting")
        self.assertNotIn("Urban Threads", switched["reply"])
        self.assertEqual(self.cases(), [])

    def test_input_state_is_not_mutated(self):
        opened = self.turn("My refund never arrived.")
        snapshot = json.dumps(opened["state"], sort_keys=True)
        self.turn("TXN40001", opened["state"])
        self.assertEqual(json.dumps(opened["state"], sort_keys=True), snapshot)


if __name__ == "__main__":
    unittest.main()
