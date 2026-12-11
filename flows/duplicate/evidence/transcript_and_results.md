# Execution Transcript & Test Evidence — M2 (Duplicate Charge)

## Commands Executed
~~~sh
python -m unittest discover -s flows/duplicate/tests -v
python -m streamlit run flows/duplicate/demo.py
python -m streamlit run app.py
~~~

## Synthetic Fixture IDs Used (`flows/duplicate/data/transactions.json`)
- **Customer `CUST001`:**
  - `TXN2001` — Blue Tokai Cafe | INR 450 | `2026-12-05` at `09:14` (Legitimate original charge)
  - `TXN2002` — Blue Tokai Cafe | INR 450 | `2026-12-05` at `09:15` (Duplicate charge)
  - `TXN2003` — Blue Tokai Cafe | INR 450 | `2026-12-02` at `17:40` (Similar charge on earlier date for disambiguation)
  - `TXN2004` — Metro Mart | INR 1200 | `2026-12-04` at `19:10` (Unrelated merchant)
- **Customer `CUST002`:**
  - `TXN2005`, `TXN2006` (Duplicate pair at Third Wave Coffee, INR 620, `2026-12-06`), `TXN2007` (Similar earlier charge, `2026-12-01`)

## Transcript 1 — Scenario S2 (Happy Path)
- **Customer:** `CUST001`
- **User:** `The café charged me twice.`
- **Assistant:** Lists `TXN2001`, `TXN2002`, and `TXN2003` (Blue Tokai Cafe, INR 450) and asks which two charges represent the same purchase. (`status="collecting"`, `case_id=None`)
- **User:** `TXN2001 and TXN2002`
- **Assistant:** Confirms pairing of `TXN2001` and `TXN2002` and asks which one should be disputed as the duplicate. (`status="collecting"`, `case_id=None`)
- **User:** `Dispute TXN2002`
- **Assistant:** Records `TXN2001` as original and `TXN2002` as disputed duplicate, and asks for a short description. (`status="collecting"`, `case_id=None`)
- **User:** `I tapped my card once at Blue Tokai Cafe and got billed twice.`
- **Assistant:** Displays the full dispute draft showing both transactions and their roles (`ORIGINAL_CHARGE` vs `DUPLICATE_DISPUTED`) and asks for explicit confirmation. (`status="awaiting_confirmation"`, `case_id=None`)
- **User:** `confirm`
- **Assistant:** Saves one `PENDING_REVIEW` case in `duplicate_cases.json` and returns `CASE-DUPLICATE-0001`. (`status="completed"`, `case_id="CASE-DUPLICATE-0001"`)

## Transcript 2 — Scenario E2 (Negative / Duplicate Selection Guard)
- **Customer:** `CUST001`
- **User:** `The café charged me twice.`
- **Assistant:** Lists `TXN2001`, `TXN2002`, and `TXN2003`.
- **User:** `TXN2001`
- **Assistant:** Retains `TXN2001` as the first charge and asks which second charge represents the same purchase.
- **User:** `TXN2001`
- **Assistant:** Rejects selecting `TXN2001` twice, retains `TXN2001` as the first charge, asks for a different second charge, and writes zero cases to disk. (`status="collecting"`, `case_id=None`)

## Expected vs. Actual Test Matrix
| Test Case | Description | Expected Outcome | Actual Outcome | Status |
|---|---|---|---|---|
| `test_s2_happy_path_duplicate_cafe_charge` | Full S2 intake with disambiguation, role assignment, draft review, and confirmation | One `PENDING_REVIEW` case saved identifying `TXN2001` (`ORIGINAL_CHARGE`) and `TXN2002` (`DUPLICATE_DISPUTED`) | Passed (`CASE-DUPLICATE-0001` saved with both roles) | PASS |
| `test_e2_selecting_same_charge_twice_rejected_and_retains_first` | Selecting `TXN2001` twice (sequentially or in one turn) | Rejected with prompt for a different second charge; first selection retained; zero cases saved | Passed | PASS |
| `test_correction_and_idempotent_confirmation` | Changing disputed ID at draft review and confirming twice | Draft updates to new disputed ID; repeat confirmation returns same `case_id` with only 1 saved record | Passed | PASS |
| `test_cancellation_leaves_no_saved_case` | User sends `cancel` mid-intake | Status transitions to `cancelled`; `case_id` is `None`; no file written | Passed | PASS |
| `test_customer_isolation` | `CUST001` attempts to reference `CUST002` IDs (`TXN2005`, `TXN2006`) | Rejected as not found in customer records; no disclosure or case creation | Passed | PASS |

## Known Limitation
Candidate matching currently uses deterministic token, accent-normalized keyword, amount, and ISO date matching rather than dense semantic embeddings; therefore, indirect merchant paraphrases (e.g., "morning espresso spot" without mentioning "café" or the merchant name) fall back to displaying the customer's full posted transaction list for manual ID selection.

## Attached Screenshots (`flows/duplicate/evidence/`)
- Prayogshala GPU Lab unit test execution (`Ran 5 tests ... OK`) and Streamlit server startup
- Prayogshala interactive Scenario S2 & E2 execution output and saved `CASE-DUPLICATE-0001` record
