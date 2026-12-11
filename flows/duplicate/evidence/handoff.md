# Individual Handoff Note — Member 2 (Duplicate Charge)

- **Name:** Mandeep Kumar
- **Registration Number:** 2024AA05854
- **Role / Feature:** M2 — Duplicate Charge (`flows/duplicate/`)
- **Branch:** `feature/duplicate`

## Owned Files & Key Functions
- `flows/duplicate/data/transactions.json` — Synthetic customer transaction fixtures for `CUST001` and `CUST002` (seeded duplicate pairs plus a third similar transaction for disambiguation).
- `flows/duplicate/flow.py` — Core dialogue state machine implementing the integration contract:
  - `handle_turn(message, state, *, customer_id, storage_dir)`
  - `_match_candidates()` — Filters customer records by transaction ID, normalized merchant/category tokens, amount, and ISO date.
  - `_build_draft()` — Renders human-readable draft identifying `ORIGINAL_CHARGE` and `DUPLICATE_DISPUTED` roles prior to confirmation.
  - `_save_case()` — Persists `PENDING_REVIEW` cases idempotently to `<storage_dir>/duplicate_cases.json`.
- `flows/duplicate/demo.py` — Standalone Streamlit chat demo invoking `handle_turn`.
- `flows/duplicate/tests/test_duplicate_flow.py` — Unit and scenario test suite (`S2`, `E2`, correction, cancellation, idempotency, customer isolation).

## Key Design Decision
Used an explicit stage-driven state machine (`match_candidates` -> `select_pair` -> `select_disputed` -> `collect_description` -> `awaiting_confirmation` -> `completed` / `cancelled`) stored in a pure JSON-serializable state dictionary. Separating `first_txn_id` / `second_txn_id` selection from `disputed_txn_id` assignment allows users to either supply both IDs in one turn or specify one ID at a time without losing context.

## Technical Challenge & Resolution
- **Challenge:** Handling repeated transaction selection (`TXN2001` followed by `TXN2001` in Scenario E2) and mid-draft corrections without losing the valid first selection or creating duplicate case records upon repeated confirmation.
- **Resolution:** Added explicit duplicate-ID guards in both single-turn and two-turn selection branches that preserve `first_txn_id` while prompting for a distinct second ID, and made `_save_case()` check for an existing `case_id` in session state so repeated confirmations remain strictly idempotent.

## Demo Steps
1. Run `python -m unittest discover -s flows/duplicate/tests -v` to verify all 5 unit/scenario tests pass.
2. Run `python -m streamlit run flows/duplicate/demo.py` (or `python -m streamlit run app.py` and select **Duplicate charge**).
3. Select `CUST001` and enter `"The café charged me twice."` -> select `"TXN2001 and TXN2002"` -> specify `"Dispute TXN2002"` -> enter a description -> reply `"confirm"` to generate `CASE-DUPLICATE-0001`.
