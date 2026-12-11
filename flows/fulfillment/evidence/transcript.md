# Missing refund or delivery transcripts

Recorded locally on 11 December 2026 with Python 3.11.3, uv 0.13.14 and Streamlit 1.67.0. Each conversation called `flows.fulfillment.flow.handle_turn` with its own temporary storage directory. The demo and the team app show the same replies.

Fixtures: `data/purchases.json` (CUST001: `TXN40001` to `TXN40004`; CUST002: `TXN50001`, `TXN50002`) and `data/guidance.json` (`GUIDE-REFUND`, `GUIDE-DELIVERY`).

## S5 · Refund never arrived, with a guidance question midway (CUST001)

```text
Cardholder: My refund never arrived.
Assistant: Which purchase is this about? Enter its transaction ID:
TXN40001 · Urban Threads · INR 2,499.00 · 2026-11-10
TXN40002 · Gadget Bay · INR 3,999.00 · 2026-11-15
TXN40003 · Urban Threads · INR 1,299.00 · 2026-11-18
TXN40004 · FitLife Studio · INR 1,800.00 · 2026-11-22

Cardholder: TXN40001
Assistant: On what date did the merchant promise the refund? For example, 2026-11-30.

Cardholder: How long do refunds usually take?
Assistant: Refund timelines (GUIDE-REFUND): Merchants usually issue a refund within 5 to 7 working days of accepting a return or cancellation. The card network can take up to 10 more working days to post it to your statement. If the date the merchant promised has passed, you can dispute the charge. Keep the return receipt or the merchant's refund confirmation.

Back to your dispute.

On what date did the merchant promise the refund? For example, 2026-11-30.

Cardholder: 2026-11-25
Assistant: Draft dispute
Purchase: TXN40001 · Urban Threads · INR 2,499.00 · 2026-11-10
Item: Denim jacket, returned to store
Reason: Promised refund not received
Promised refund date: 2026-11-25
Guidance: Refund timelines (GUIDE-REFUND): Merchants usually issue a refund within ... refund confirmation.

Type confirm to save, or change date, change purchase, change reason, or cancel.

Cardholder: confirm
Assistant: Case FULFILLMENT-37372329C789 is PENDING_REVIEW for TXN40001 · Urban Threads · INR 2,499.00 · 2026-11-10. Reason: Promised refund not received. Promised refund date: 2026-11-25.

Saved case files: 1
reason = refund_not_received, purchase.id = TXN40001, promised_refund_date = 2026-11-25,
guidance_id = GUIDE-REFUND, guidance_viewed = ["GUIDE-REFUND"], status = PENDING_REVIEW
```

The guidance question did not change the purchase or reason. The reply asked again for the promised refund date, and the saved case kept `TXN40001` with the refund reason.

## S6 · Order never arrived (CUST001)

```text
Cardholder: My order never arrived.
Assistant: Which purchase is this about? Enter its transaction ID:
TXN40001 · Urban Threads · INR 2,499.00 · 2026-11-10
TXN40002 · Gadget Bay · INR 3,999.00 · 2026-11-15
TXN40003 · Urban Threads · INR 1,299.00 · 2026-11-18
TXN40004 · FitLife Studio · INR 1,800.00 · 2026-11-22

Cardholder: Gadget Bay
Assistant: What was the expected delivery date? For example, 2026-11-30.

Cardholder: What should I do while I wait?
Assistant: Goods or services not received (GUIDE-DELIVERY): Check the order tracking page and contact the merchant first. Allow 2 working days past the expected delivery date for courier delays. If the goods or service still have not arrived, you can dispute the charge. Keep the order confirmation and any messages with the merchant.

Back to your dispute.

What was the expected delivery date? For example, 2026-11-30.

Cardholder: Dec 1, 2026
Assistant: Draft dispute
Purchase: TXN40002 · Gadget Bay · INR 3,999.00 · 2026-11-15
Item: Wireless headphones, home delivery
Reason: Goods or services not received
Expected delivery date: 2026-12-01
Guidance: Goods or services not received (GUIDE-DELIVERY): Check the order tracking page ... messages with the merchant.

Type confirm to save, or change date, change purchase, change reason, or cancel.

Cardholder: confirm
Assistant: Case FULFILLMENT-E7C0C64F6AED is PENDING_REVIEW for TXN40002 · Gadget Bay · INR 3,999.00 · 2026-11-15. Reason: Goods or services not received. Expected delivery date: 2026-12-01.

Saved case files: 1
reason = goods_not_received, purchase.id = TXN40002, expected_delivery_date = 2026-12-01,
guidance_id = GUIDE-DELIVERY, status = PENDING_REVIEW
```

## Negative · Unknown and other-customer IDs, then cancel (CUST001)

```text
Cardholder: My refund never arrived.
Assistant: Which purchase is this about? Enter its transaction ID: (CUST001's four purchases listed)

Cardholder: TXN99999
Assistant: I couldn't find that purchase in your records.

Which purchase is this about? Enter its transaction ID: (same list)

Cardholder: TXN50001
Assistant: I couldn't find that purchase in your records.

Which purchase is this about? Enter its transaction ID: (same list)

Cardholder: cancel
Assistant: This intake was cancelled. Start a new intake to dispute a purchase.

Saved case files: 0
```

`TXN50001` belongs to CUST002. The reply matches the reply for a nonexistent ID and does not reveal SkyHop Airlines.

## Correction · Revised date needs fresh confirmation (CUST002)

```text
Cardholder: My refund for TXN50001 never arrived.
Assistant: On what date did the merchant promise the refund? For example, 2026-11-30.

Cardholder: 2026-11-20
Assistant: Draft dispute
Purchase: TXN50001 · SkyHop Airlines · INR 5,400.00 · 2026-11-05
...
Promised refund date: 2026-11-20

Cardholder: Actually it was promised for 22 November 2026
Assistant: Updated the date. Please review the revised draft.

Draft dispute
Purchase: TXN50001 · SkyHop Airlines · INR 5,400.00 · 2026-11-05
...
Promised refund date: 2026-11-22

Cardholder: confirm
Assistant: Case FULFILLMENT-EA8EE7418104 is PENDING_REVIEW for TXN50001 · SkyHop Airlines · INR 5,400.00 · 2026-11-05. Reason: Promised refund not received. Promised refund date: 2026-11-22.

Saved case files: 1 (promised_refund_date = 2026-11-22)
```
