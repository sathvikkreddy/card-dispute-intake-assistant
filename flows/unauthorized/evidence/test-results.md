# Member 1 test results

Verified locally on 7 December 2026 using CPython 3.11.18, uv 0.13.13, and Streamlit 1.67.0. A fresh copy of the project created its own `.venv` with `uv sync --locked --offline` after the initial download. A separate virtual environment also installed the exported requirements with `uv pip sync --require-hashes`.

| Check | Expected | Observed |
|---|---|---|
| S1 · `CUST001`, `TXN10001` | Show draft before saving, create one `PENDING_REVIEW` case and retrieve it by reference | Passed. The lookup returned the saved reference and charge. |
| E1 · `CUST001`, `TXN99999` and `TXN20001` | Same retry for both IDs, no details about the other customer, zero cases | Passed. The replies matched and the case count stayed at zero. |
| Merchant and amount | `Metro Market ₹1,250.00` selects `TXN10001`. `Cafe Cedar ₹450` asks the customer to choose between `TXN10002` and `TXN10003`. | Passed. |
| Description correction | Require fresh confirmation and save the corrected description | Passed. |
| Charge correction and cancellation | Show the new charge and save zero cases after cancellation | Passed. |
| Concurrent confirmation | Two confirmation calls for one draft return the same reference and save one case | Passed. |
| Customer switch | A carried-over draft reveals no prior customer's charge details and saves zero cases | Passed. |

```text
$ uv run --locked --offline python -m unittest discover -s flows/unauthorized/tests -v
Ran 7 tests
OK

PASS flows/unauthorized/demo.py: both retries, draft, confirmation and case lookup
PASS app.py: both retries, draft, confirmation and case lookup

flows/unauthorized/demo.py: HTTP 200, ok
app.py: HTTP 200, ok
```

The conversation checks used `streamlit.testing.v1.AppTest` with the real unauthorized-charge handler. Both Streamlit servers also returned HTTP 200 from `/_stcore/health` on loopback. The team app can be checked with all four flows after the other handlers are present. Prayogshala verification and the GitHub PR are pending.
