# Member 1 handoff

Sathvik · 2025AA05679 · Unauthorized charge

## Ownership

- `flow.py` exposes `handle_turn` and implements transaction matching, clarification, draft review, correction, confirmation, cancellation, and case lookup.
- `transactions.json` provides four synthetic charges across two demo customers. `store.py` keeps one JSON record per confirmed intake.
- `demo.py` runs the standalone Streamlit conversation. `tests/test_flow.py` covers S1, E1, and five additional flow checks.
- At the repository root, `app.py` loads available handlers and stores each flow's chat and state by demo customer. `pyproject.toml`, `.python-version`, `uv.lock`, and `requirements.txt` define the shared Python environment.

## Design and implementation

The handler scopes transaction searches to the current customer. An unknown ID and another customer's ID produce the same retry prompt. In an ambiguous match, the assistant lists only that customer's matching charges and asks for one transaction ID.

A confirmation can be retried before the updated session state reaches the app. The flow assigns a stable reference when it creates the draft. The store publishes a fully written record using an exclusive hard link, so concurrent retries of that confirmation return the same record.

## Demo

```sh
uv sync --locked
uv run --locked python -m streamlit run flows/unauthorized/demo.py
uv run --locked python -m unittest discover -s flows/unauthorized/tests -v
```

1. Choose `CUST001` and enter `I don't recognize TXN10001.`
2. Describe the issue. Review the draft and type `confirm`.
3. Copy the reference, click **Start new intake**, and paste the reference to retrieve the pending case.
4. Start a new intake and try `TXN99999` and `TXN20001`. Both should ask for another charge.

See [transcripts](transcript.md) and [test results](test-results.md). The rule-based lookup expects a fixture merchant name, an amount, or a transaction ID. It has no fuzzy name matching.
