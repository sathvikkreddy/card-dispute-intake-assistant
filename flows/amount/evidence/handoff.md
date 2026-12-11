# Member 3 handoff

Vishal Kadiwala · 2025AA05392 · Incorrect amount

## Ownership

- `flow.py` exposes `handle_turn(message, state, *, customer_id, storage_dir)` and implements transaction lookup, agreed amount collection, decimal discrepancy calculation, draft review, correction, confirmation, cancellation, repeat confirmation, and case lookup.
- `data/transactions.json` provides synthetic posted charges for `CUST001` and `CUST002`.
- `store.py` publishes one JSON record per confirmed intake using an atomic hard-link operation.
- `demo.py` runs the standalone Streamlit chat demo.
- `tests/test_amount_flow.py` covers S3, S4, invalid amounts, cancellations, customer isolation, repeat confirmation, and concurrent confirmation.

## Design decision

The flow keeps the posted amount from the selected transaction separate from the claimed/agreed amount supplied by the cardholder. Decimal arithmetic calculates the absolute discrepancy; formatting is used only for display and JSON persistence retains the decimal string. The draft assigns a stable `AMOUNT-<12 hex>` reference before confirmation so concurrent or repeated confirmation calls resolve to the same case.

## Technical challenge and resolution

**Challenge:** S3 contains two amounts in one sentence, and S4 supplies a revised amount during draft review. The handler must identify the posted transaction and the agreed amount without mixing the values.

**Resolution:** transaction IDs and exact posted amounts are used to select the charge. The handler uses a regex that prioritizes text such as “agreed”, “expected”, “quoted”, or “offered” to extract the claimed amount. At draft review, an explicitly mentioned amount replaces the previous claimed amount and regenerates the draft. Any correction changes the draft state and requires another explicit confirmation. Concurrent writes use a stable case ID and exclusive case creation.

## Demo steps

```sh
uv sync --locked
uv run --locked python -m streamlit run flows/amount/demo.py
uv run --locked python -m unittest discover -s flows/amount/tests -v
```

1. Choose `CUST001`.
2. Enter `I agreed to ₹1,500 but was charged ₹1,800.` The draft should select `TXN30001` and show an INR 300 discrepancy.
3. Enter `Actually, I agreed to ₹1,600.` The revised draft should preserve `TXN30001`, show INR 200, and remain awaiting confirmation.
4. Enter `confirm`. The saved case should be `PENDING_REVIEW`.
5. Start a new intake and try `TXN39999` or `TXN30003`. Unknown and other-customer IDs should receive the same retry and create no case.

See [transcript](transcript.md) and [test results](test-results.md). The implementation is rule-based and supports explicit currency amounts, commas, and one or two decimal places.
