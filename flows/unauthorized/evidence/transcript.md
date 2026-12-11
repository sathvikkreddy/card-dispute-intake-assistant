# Unauthorized charge transcripts

Recorded locally with Python 3.11.18 on 7 December 2026.
Both scenarios used demo customer CUST001 and separate temporary storage directories.

## S1 · Confirm and retrieve a case

```text
Cardholder: I don't recognize TXN10001.
Assistant: I found TXN10001 · Metro Market · INR 1,250.00 · 2026-11-20. Briefly describe why you don't recognize this charge.

Cardholder: I was travelling and didn't make this purchase.
Assistant: Draft dispute
Charge: TXN10001 · Metro Market · INR 1,250.00 · 2026-11-20
Reason: Unauthorized charge
Description: I was travelling and didn't make this purchase.

Type confirm to save, change description or change charge to edit, or cancel.

Cardholder: confirm
Assistant: Case UNAUTHORIZED-494CEC99CE1A47D1942837B2DCBD4B90 is PENDING_REVIEW for TXN10001 · Metro Market · INR 1,250.00 · 2026-11-20. Reason: Unauthorized charge.

Cardholder (new intake): Look up UNAUTHORIZED-494CEC99CE1A47D1942837B2DCBD4B90
Assistant: Case UNAUTHORIZED-494CEC99CE1A47D1942837B2DCBD4B90 is PENDING_REVIEW for TXN10001 · Metro Market · INR 1,250.00 · 2026-11-20. Reason: Unauthorized charge.

Saved case files: 1
```

## E1 · Reject unknown and other-customer charges

```text
Cardholder: I don't recognize TXN99999.
Assistant: I couldn't find that charge in your records. Which charge do you dispute? Enter its transaction ID, or the merchant and amount.

Cardholder: I don't recognize TXN20001.
Assistant: I couldn't find that charge in your records. Which charge do you dispute? Enter its transaction ID, or the merchant and amount.

Saved case files: 0
```
