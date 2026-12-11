# Card Dispute Intake Assistant

A conversational assistant for cardholders who need to dispute a synthetic transaction. It finds the charge, collects the reason, asks for missing details, and shows a draft for correction. On explicit confirmation it saves one mock case as `PENDING_REVIEW` and returns a reference the user can look up.

**BITS WILP · Conversational AI · Assignment 1, Phase I · Finance project 20**

**Project status** — The shared Python environment and team entry point are ready. Each member develops their dispute flow on a feature branch.

[Python setup](#python-setup) · [Choose your role](#choose-your-role) · [Integration contract](#integration-contract) · [Individual handoff](#individual-handoff) · [Submission checklist](#submission-checklist)

## Python setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root. uv reads `.python-version`, installs Python 3.11 if needed, and creates the local `.venv` from `uv.lock`.

```sh
uv sync --locked
```

Run `uv run --locked python -m streamlit run app.py` to open the team entry point. Its dispute menu lists the flows present in the checkout. Use `CUST001` and `CUST002` as the synthetic customer IDs so the team app can use each member's fixtures. Saved cases live in the Git-ignored `.local-data/` folder.

`uv run` uses the virtual environment automatically. To activate it for direct `python` commands, use `source .venv/bin/activate` on macOS or Linux, or `& .venv\Scripts\Activate.ps1` in PowerShell.

For a Prayogshala environment with Python 3.11+ and pip, the exported `requirements.txt` supports the original install command.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If project dependencies change, update `pyproject.toml`, run `uv lock`, and regenerate `requirements.txt` with `uv export --locked --no-emit-project --format requirements.txt -o requirements.txt`. Include both generated files in the dependency change.

## Choose your role

Each member builds one complete dispute conversation, from the first message to a saved mock case. Your folder contains everything needed to run, test, and demonstrate your work in BITS Prayogshala. You can open your PR as soon as your own acceptance checks pass. The team later combines the four conversations in one application for the official submission.

| Member | Name / registration | Feature and owned folder | Suggested branch |
|---|---|---|---|
| M1 | Sathvik / 2025AA05679 | Unauthorized charge · `flows/unauthorized/` | `feature/unauthorized` |
| M2 | Mandeep Kumar / 2024AA05854 | Duplicate charge · `flows/duplicate/` | `feature/duplicate` |
| M3 | Vishal Kadiwala / 2025AA05392 | Incorrect amount · `flows/amount/` | `feature/amount` |
| M4 | TBD | Missing refund or delivery · `flows/fulfillment/` | `feature/fulfillment` |

**Start on your own branch from `main`.** Work inside your assigned folder, including its synthetic transactions, tests, and evidence. Use Python 3.11+ and Streamlit for a chat-style web interface. Manage Streamlit in the root `pyproject.toml` and export the resolved dependencies to `requirements.txt` for the pip workflow. Each feature implements its own dialogue rules and small local case store, and its `demo.py` provides a standalone Streamlit demo. This modest duplication lets each member deliver real working code without waiting for a shared database or API.

### M1 · Unauthorized charge

- [x] Seed synthetic charges for two customers. Support lookup by ID or by merchant and amount within the current customer’s records.
- [x] Handle “I don’t recognize this charge,” clarify ambiguous matches, collect a description, and display the selected charge for confirmation.
- [x] **S1** — Start with “I don’t recognize TXN10001.” Confirm a valid charge and retrieve the resulting pending case by reference.
- [x] **E1** — Try an unknown ID and another customer’s ID. Verify a retry prompt, no disclosure of another customer’s details, and zero cases created.
- [x] Record [transcripts](flows/unauthorized/evidence/transcript.md), [expected and actual test results](flows/unauthorized/evidence/test-results.md), and the [individual handoff](flows/unauthorized/evidence/handoff.md).
- [ ] Run the demo and tests in BITS Prayogshala and capture the run.
- [ ] Open the feature PR with the evidence path and tested commit.

### M2 · Duplicate charge

- [x] Seed a plausible duplicate pair and a third similar charge. Match candidates using merchant, amount, and date.
- [x] Ask which two charges represent the same purchase. Retain the first selection while clarifying the second. Capture which charge the customer disputes.
- [x] **S2** — Start with “The café charged me twice.” Select two distinct records and verify that the saved case identifies both and their roles.
- [x] **E2** — Select the same charge twice. Ask for a different second charge and confirm that no case was saved.

### M3 · Incorrect amount

- [x] Seed posted charges and collect the amount the customer agreed to pay. Keep the posted amount and claimed amount in separate fields.
- [x] Use decimal currency arithmetic. Reject invalid amounts, calculate the difference, and regenerate the draft after a correction.
- [x] **S3** — Start with “I agreed to ₹1,500 but was charged ₹1,800.” Verify the selected transaction and ₹300 discrepancy.
- [x] **S4** — At draft review say “Actually, I agreed to ₹1,600.” Preserve the transaction, show the revised ₹200 discrepancy, and require fresh confirmation before saving.
- [x] Record [transcripts](flows/amount/evidence/transcript.md), [expected and actual test results](flows/amount/evidence/test-results.md), and the [individual handoff](flows/amount/evidence/handoff.md).

### M4 · Missing refund or delivery

- [x] Seed purchases and two mock guidance records. Distinguish a promised refund from goods or services that never arrived.
- [x] Ask for the promised refund date or expected delivery date, as appropriate. Answer an intervening guidance question and resume at the missing field.
- [x] **S5** — Start with “My refund never arrived.” Ask for guidance midway, then supply the date. Verify that the final case retains the original purchase and refund reason.
- [x] **S6** — Start with “My order never arrived.” Verify that the assistant asks for the delivery date, retrieves delivery guidance, and saves the correct reason.
- [x] Record [transcripts](flows/fulfillment/evidence/transcript.md), [expected and actual test results](flows/fulfillment/evidence/test-results.md), and the [individual handoff](flows/fulfillment/evidence/handoff.md).
- [x] Run the demo and tests in BITS Prayogshala and capture the run.
- [x] Open the feature PR with the evidence path and tested commit.

## Integration contract

Every folder exposes the same small Python interface. Members can implement against this specification on day one. The team Streamlit app owns flow selection, chat rendering, and session state through `st.session_state`. Each flow owns interpretation of its messages, validation, context updates, and case creation.

| In each feature folder | Contract |
|---|---|
| `flow.py` | Export `handle_turn(message, state, *, customer_id, storage_dir)`. Return a dictionary with `reply` (text), `state` (JSON-compatible dictionary), `status`, and `case_id` (string or null). |
| State lifecycle | Start with an empty dictionary. On subsequent calls pass back the returned state for that session. Allowed status values are `collecting`, `awaiting_confirmation`, `completed`, and `cancelled`. Put the human-readable draft in `reply` before accepting confirmation. |
| Data and persistence | Read synthetic fixtures relative to the feature file. Write cases only under the supplied storage directory using a feature-specific filename. Include the feature name in case references. Repeat confirmation for the same intake returns the same case reference. |
| `demo.py` and `tests/` | The standalone Streamlit demo calls the same handler as the team app. Tests call it with a temporary storage directory and assert both the conversation result and saved data. |

Each flow handles missing information, correction, cancellation, and explicit confirmation. A correction invalidates prior approval. A cancellation before confirmation leaves no saved case. Keep flow imports inside the feature. Declare shared UI dependencies in the root `pyproject.toml`.

## Individual handoff

Run these commands from the repository root on your branch. Replace `duplicate` with your assigned folder.

```sh
uv sync --locked
uv run --locked python -m streamlit run flows/duplicate/demo.py
uv run --locked python -m unittest discover -s flows/duplicate/tests
```

- [ ] Run both commands from a clean checkout of your branch in Prayogshala. The demo works even when the other three feature folders are absent.
- [ ] Save a transcript and expected/actual test results under your folder’s `evidence/`. Include the commands, fixture IDs, screenshot or log, and one known limitation.
- [ ] Add a short handoff note alongside the evidence with your name, registration number, owned files/functions, design decision, technical challenge and resolution, and demo steps.
- [ ] Open your feature PR with the evidence path and tested commit. This completes the independent handoff. Keep the PR link for the contribution matrix.

## Team assembly and milestones

| When | Owner | Deliverable |
|---|---|---|
| Week 1 | Each member independently | Build a working conversation in the owned folder and capture an initial Prayogshala run. |
| Week 2 | Each member independently | Complete the assigned scenarios, tests, evidence, and individual PR. |
| Week 2–3 | M1, separate integration PR | Add root `app.py` as the combined Streamlit app with a dispute-type menu. Dispatch to each real handler, retain its returned state in `st.session_state`, and display its reply. Verify `python3 -m streamlit run app.py` on the merged revision. |
| Week 3 | M2 | Run S1–S6 and E1–E2 through the combined app. Collect five or more working transcripts, actual results, and limitations. Report scenario success as passed scenarios divided by attempted scenarios, and explain failures. |
| Week 3 | M3 | Assemble the PDF and contribution matrix using each member’s handoff. Verify the architecture diagram matches the merged code. |
| Week 3 | M4, with all presenters | Assemble the Stream demonstration, verify playback permissions, and coordinate the final release checklist. |

**Group completion check** — From the tagged revision, a teammate can start one application, select any dispute type, and reach the appropriate outcome. Individual branch demos provide ownership evidence. The assignment still requires one runnable repository, one report, and one four-person recording.

## Submission checklist

- [ ] **Report PDF** — Include the cover with all four names and registration numbers, abstract, approved scope and use cases, measurable objectives, benefits, requirements, and boundaries.
- [ ] **Design evidence** — Include labeled high-level and component diagrams, preprocessing, dialogue state, interfaces, data flow, deployment approach, and trade-offs. Explain any libraries, APIs, or pretrained pipelines used.
- [ ] **Execution evidence** — Include five working transcripts, at least five scenario tests and two negative/edge tests with expected and actual results, Prayogshala development/testing screenshots, measured results, defects, and limitations.
- [ ] **Reproducibility** — Record dependencies, test workload, measurement procedure, and applicable model identifiers, inference settings, quantization, and batch sizes. Repeat measurements where appropriate.
- [ ] **Individual evidence** — For each member, record registration number, owned feature, files/functions, commit or PR links, demonstrated component, one challenge and resolution, and video timestamps.
- [ ] **Microsoft Stream** — Record 12–20 minutes of screen and voice. A 16-minute plan gives two minutes for a shared introduction and 3½ minutes per member. Show startup, repository structure, and S1–S5 across the recording. Each member identifies their own code, explains a decision, runs their component, and describes a resolved challenge.
- [ ] **Repository** — Verify setup, fixture initialization, Streamlit startup, tests, and evaluation from a clean clone. Include `requirements.txt` and placeholder configuration if needed. Preserve readable commits and tag the tested revision `assignment-1`.
- [ ] **Final checks** — Put the GitHub and Stream links in the report, test faculty access and playback, cite sources, disclose meaningful AI assistance, and check that screenshots, commits, results, and timestamps agree.
- [ ] **Phase II** — Document a proposed extension, such as broader language evaluation or interruption recovery. Continue in this repository and preserve the Phase I tag.
