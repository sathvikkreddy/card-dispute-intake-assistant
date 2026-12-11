# Member 4 handoff

TODO: name · TODO: registration number · Missing refund or delivery

## Ownership

- `flow.py` exposes `handle_turn(message, state, *, customer_id, storage_dir)`. Main functions:
  - `_detect_reason` distinguishes a promised refund from goods or services that never arrived.
  - `_find_purchases` looks up purchases only within the current customer's records.
  - `_parse_date` reads the date, and `_fill` validates it.
  - `_guidance_reply` answers guidance questions.
  - `_review` handles draft review, corrections and confirmation.
- `data/purchases.json` has six synthetic purchases across CUST001 and CUST002. `data/guidance.json` has two mock guidance records: `GUIDE-REFUND` and `GUIDE-DELIVERY`.
- `store.py` keeps one JSON record per confirmed intake (`FULFILLMENT-<12 hex>.json`) under the supplied storage directory.
- `demo.py` is the standalone Streamlit demo. `tests/test_fulfillment_flow.py` has 15 tests, including S5 and S6.

## Design decision

The flow fills three fields: reason, purchase and date. Each turn reads whatever fields the message supplies, in any order, then asks for the first field still missing. The prompt for the date follows the reason: "promised refund date" for refunds, "expected delivery date" for deliveries. The saved field name differs too (`promised_refund_date` or `expected_delivery_date`), so the case can't be read the wrong way.

## Technical challenge and resolution

**Challenge:** S5 asks for a guidance question in the middle of the intake. A question like "Should I wait until 2026-12-05?" contains a date, and "How long do refunds take?" contains the word "refund". Reading slots from those messages would silently fill the date or change the reason.

**Resolution:** a question is detected first, by a trailing `?` or a leading question word. It gets a guidance answer chosen from the question's topic or the current reason, and fills no field. The reply then asks again for whatever field is still missing ("Back to your dispute. On what date ..."). The IDs of guidance records the customer viewed are stored with the case. A question asked at draft review leaves the draft awaiting confirmation. A real correction, such as a new date, a `change ...` command or a different transaction ID, regenerates the draft and needs a fresh `confirm`.

## Demo steps

```sh
uv sync --locked
uv run --locked python -m streamlit run flows/fulfillment/demo.py
uv run --locked python -m unittest discover -s flows/fulfillment/tests -v
```

1. **S5:** choose `CUST001`. Type `My refund never arrived.`, then `TXN40001`, then `How long do refunds usually take?`. The assistant answers, then asks for the date again. Type `2026-11-25`, review the draft, then type `confirm`.
2. Click **Start new intake** and paste the `FULFILLMENT-...` reference to retrieve the pending case.
3. **S6:** start a new intake. Type `My order never arrived.`, then `Gadget Bay`, then `Dec 1, 2026`. The draft shows the `GUIDE-DELIVERY` guidance. Type `confirm`.
4. **Negative:** start a new intake. Type `My refund never arrived.`, then `TXN99999`, then `TXN50001`. Both get the same retry reply. Type `cancel`; no case is saved.

See [transcripts](transcript.md) and [test results](test-results.md).
