# Member 4 test results

Verified locally on 11 December 2026 on Windows 11 with CPython 3.11.3, uv 0.13.14 and Streamlit 1.67.0, after `uv sync --locked`.

| Check | Fixture IDs | Expected | Actual |
|---|---|---|---|
| **S5** · refund, guidance question midway | CUST001, `TXN40001`, `GUIDE-REFUND` | Ask for the promised refund date. Answer the question and ask for the date again. Save one case with the original purchase and the refund reason. | Passed |
| **S6** · order never arrived | CUST001, `TXN40002`, `GUIDE-DELIVERY` | Ask for the expected delivery date, retrieve delivery guidance, save `goods_not_received` | Passed |
| Unknown and other-customer IDs | `TXN99999`, `TXN50001` (CUST002) | Same retry reply for both, no CUST002 details, zero cases | Passed |
| Ambiguous merchant | `Urban Threads` → `TXN40001`, `TXN40003` | List only the two matching purchases and ask for an ID | Passed |
| Unclear reason | n/a | Ask whether it is a refund or a delivery, then continue | Passed |
| All fields in one message | `TXN40001`, `28/11/2026` | Go straight to the draft | Passed |
| Invalid dates | `TXN40001` | Reject unreadable, impossible (`2026-02-30`), before-purchase and future dates. Store no date. | Passed |
| Date correction at review | `TXN40001` | Regenerate the draft with the new date, save nothing until a fresh confirm | Passed |
| `change date` / `change reason` / `change purchase` | `TXN40001` | Return to collecting. Keep the fields that were not changed. An early `confirm` saves nothing. | Passed |
| Question at review | `GUIDE-REFUND` | Answer and keep the draft awaiting confirmation | Passed |
| Cancellation | `TXN40001` | Status `cancelled`, a later `confirm` saves nothing | Passed |
| Repeat and concurrent confirmation | `TXN40001` | Same case reference, one case file | Passed |
| Case lookup by reference | CUST001 vs CUST002 | Owner sees `PENDING_REVIEW`. Other customer gets "couldn't find" and no details. | Passed |
| Customer switch mid-draft | CUST001 → CUST002 | Draft discarded, nothing saved, no leak | Passed |
| Contract shape | all | `reply`, `state`, `status`, `case_id`. JSON-compatible state, allowed status values, input state not mutated. | Passed |

```text
$ uv run --locked python -m unittest discover -s flows/fulfillment/tests -v
...
Ran 15 tests in 0.170s

OK

PASS flows/fulfillment/demo.py -> draft shown after guidance interruption
PASS app.py -> draft shown after guidance interruption
flows/fulfillment/demo.py: GET /_stcore/health -> ok
```

The two PASS lines came from `streamlit.testing.v1.AppTest`, which drove S5 through the standalone demo and through the team `app.py` with "Missing refund or delivery" selected. The health check came from a headless `streamlit run` of the demo on loopback. Prayogshala verification is still pending.

## Known limitation

Understanding is rule-based (keywords and regular expressions). A date must include a day and month, such as `2026-11-25`, `25/11/2026`, `25 November 2026` or `Dec 1, 2026`. Relative dates like "last Friday" are not understood. Any message ending in `?`, or starting with a question word such as "how" or "should", gets a guidance answer and fills no fields. So "My refund for TXN40001 never arrived, what now?" answers the question but doesn't select the purchase.
