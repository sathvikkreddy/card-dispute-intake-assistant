# Member 3 test results

Verified locally on 11 December 2026 on Windows 11 with CPython 3.11.16, uv 0.13.13 or newer, and Streamlit 1.67.0 after `uv sync --locked`.

| Check | Fixture IDs | Expected | Actual |
|---|---|---|---|
| S3 · agreed 1,500, posted 1,800 | CUST001, `TXN30001` | Select the posted charge and show INR 300 discrepancy; save one `PENDING_REVIEW` case on confirmation | Passed |
| S4 · corrected agreed amount at review | CUST001, `TXN30001` | Preserve the transaction, show INR 200 discrepancy, save nothing until fresh confirmation | Passed |
| Confirmation, correction and repeat | CUST001, `TXN30001` | A repeat confirmation returns the same case reference and creates one case file | Passed |
| Invalid amount and cancellation | CUST001, `TXN30001` | Reject a non-currency message and leave zero cases after cancellation | Passed |
| Unknown and foreign transaction | `TXN39999`, `TXN30003` | Return a retry without disclosing CUST002 data and create zero cases | Passed |
| Concurrent confirmation | CUST001, `TXN30001` | Parallel confirmations return the same reference and publish one case file | Passed |

```text
$ uv run --locked python -m unittest discover -s flows/amount/tests -v
test_concurrent_confirmation_saves_once ... ok
test_confirmation_correction_and_repeat_save ... ok
test_foreign_and_unknown_transaction_are_rejected ... ok
test_invalid_amount_and_cancellation ... ok
test_s3_initial_sentence_saves_correct_discrepancy ... ok
test_s4_correction_regenerates_and_requires_fresh_confirmation ... ok

Ran 6 tests in 0.072s

OK
```

The standalone demo was started with:

```text
uv run --locked python -m streamlit run flows/amount/demo.py --server.headless true --server.address 127.0.0.1 --server.port 8511
```

The loopback health endpoint `/_stcore/health` returned HTTP 200. This verifies local demo startup only; it is not a Prayogshala capture.

## Known limitation

Amount understanding is rule-based. It accepts explicit decimal values and comma-separated amounts but does not understand words such as “one thousand five hundred” or relative currency conversions. The flow relies on the posted charge fixture for the transaction; an ambiguous merchant or posted amount may require a transaction ID.
