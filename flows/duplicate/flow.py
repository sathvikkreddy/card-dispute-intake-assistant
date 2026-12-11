"""Dialogue handler for Duplicate Charge disputes (Member 2)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parent / "data" / "transactions.json"
CASES_FILENAME = "duplicate_cases.json"

CANCEL_WORDS = {"cancel", "stop", "abort", "quit", "exit", "nevermind", "never mind"}
CONFIRM_WORDS = {"yes", "y", "confirm", "confirmed", "submit", "approve", "proceed", "ok", "okay"}
REJECT_WORDS = {"no", "n", "edit", "change", "modify", "update", "back"}


def _normalize_text(text: str) -> str:
    """Lowercase and normalize accented characters like café -> cafe."""
    return (
        text.lower()
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .strip()
    )


def _load_transactions(customer_id: str) -> list[dict[str, Any]]:
    """Load synthetic transactions belonging to the given customer."""
    if not DATA_PATH.is_file():
        return []
    records = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return [r for r in records if r.get("customer_id") == customer_id]


def _format_txn(txn: dict[str, Any]) -> str:
    """Format a single transaction cleanly for plain-text Streamlit rendering."""
    time_part = f" at {txn['time']}" if txn.get("time") else ""
    return (
        f"- {txn['transaction_id']}: {txn['merchant']} | "
        f"{txn['currency']} {txn['amount']} | {txn['transaction_date']}{time_part}"
    )


def _extract_txn_ids(message: str) -> list[str]:
    """Extract transaction ID tokens (e.g., TXN2001) preserving order."""
    return [m.upper() for m in re.findall(r"\bTXN\d+\b", message, flags=re.IGNORECASE)]


def _extract_amount(message: str) -> int | float | None:
    """Extract numeric currency amount if mentioned (e.g., ₹450, Rs 450, 450)."""
    match = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\b", message, flags=re.IGNORECASE)
    if not match:
        return None
    raw = match.group(1).replace(",", "")
    # Avoid treating bare numbers that were part of TXN2001 as amounts
    if re.search(rf"\bTXN{re.escape(raw)}\b", message, flags=re.IGNORECASE):
        return None
    val = float(raw)
    return int(val) if val.is_integer() else val


def _extract_date(message: str) -> str | None:
    """Extract ISO date (YYYY-MM-DD) if present."""
    match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", message)
    return match.group(1) if match else None


def _match_candidates(message: str, customer_txns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Match candidate transactions using transaction ID, merchant/category, amount, and date."""
    norm_msg = _normalize_text(message)
    mentioned_ids = set(_extract_txn_ids(message))
    amount = _extract_amount(message)
    date_str = _extract_date(message)

    # 1. If specific TXN IDs were mentioned, match those first
    if mentioned_ids:
        by_id = [t for t in customer_txns if t["transaction_id"] in mentioned_ids]
        if by_id:
            # Also include sibling charges from the same merchant so user can pair them
            merchants = {t["merchant"] for t in by_id}
            return [t for t in customer_txns if t["merchant"] in merchants]

    # 2. Score candidates by merchant, category, amount, and date
    matches: list[dict[str, Any]] = []
    for txn in customer_txns:
        merchant_norm = _normalize_text(txn["merchant"])
        category_norm = _normalize_text(txn.get("category", ""))

        merchant_tokens = [tok for tok in re.findall(r"[a-z0-9]+", merchant_norm) if len(tok) > 2]
        merchant_hit = (
            merchant_norm in norm_msg
            or (category_norm and category_norm in norm_msg)
            or any(tok in norm_msg for tok in merchant_tokens)
        )
        amount_hit = amount is not None and txn["amount"] == amount
        date_hit = date_str is not None and txn["transaction_date"] == date_str

        if merchant_hit or amount_hit or date_hit:
            # If user specified multiple constraints, narrow down appropriately
            if merchant_hit and amount is not None and not amount_hit:
                continue
            if merchant_hit and date_str is not None and not date_hit:
                continue
            matches.append(txn)

    return matches


def _build_draft(state: dict[str, Any], txn_map: dict[str, dict[str, Any]]) -> str:
    """Generate human-readable draft summary for explicit confirmation."""
    first_id = state["first_txn_id"]
    second_id = state["second_txn_id"]
    disputed_id = state["disputed_txn_id"]
    original_id = second_id if disputed_id == first_id else first_id

    orig = txn_map[original_id]
    disp = txn_map[disputed_id]

    lines = [
        "Please review your Duplicate Charge dispute draft:",
        f"- Dispute Category: DUPLICATE_TRANSACTION",
        f"- Merchant: {disp['merchant']}",
        f"- Original Valid Charge: {orig['transaction_id']} ({orig['currency']} {orig['amount']} on {orig['transaction_date']} at {orig.get('time', 'N/A')})",
        f"- Disputed Duplicate Charge: {disp['transaction_id']} ({disp['currency']} {disp['amount']} on {disp['transaction_date']} at {disp.get('time', 'N/A')})",
        f"- Customer Description: {state['description']}",
        "",
        "Reply 'confirm' to submit this case for review, 'edit' to make changes, or 'cancel' to discard.",
    ]
    return "\n".join(lines)


def _save_case(
    state: dict[str, Any],
    txn_map: dict[str, dict[str, Any]],
    customer_id: str,
    storage_dir: Path,
) -> str:
    """Persist one PENDING_REVIEW duplicate dispute case idempotently."""
    if state.get("case_id"):
        return state["case_id"]

    storage_dir.mkdir(parents=True, exist_ok=True)
    cases_file = storage_dir / CASES_FILENAME

    existing: list[dict[str, Any]] = []
    if cases_file.is_file():
        try:
            existing = json.loads(cases_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = []

    next_num = len(existing) + 1
    case_id = f"CASE-DUPLICATE-{next_num:04d}"

    first_id = state["first_txn_id"]
    second_id = state["second_txn_id"]
    disputed_id = state["disputed_txn_id"]
    original_id = second_id if disputed_id == first_id else first_id

    orig = txn_map[original_id]
    disp = txn_map[disputed_id]

    record = {
        "case_id": case_id,
        "feature": "duplicate",
        "dispute_reason": "DUPLICATE_TRANSACTION",
        "status": "PENDING_REVIEW",
        "customer_id": customer_id,
        "merchant": disp["merchant"],
        "amount": disp["amount"],
        "currency": disp["currency"],
        "original_transaction_id": original_id,
        "disputed_transaction_id": disputed_id,
        "transactions": [
            {
                "transaction_id": original_id,
                "role": "ORIGINAL_CHARGE",
                "amount": orig["amount"],
                "currency": orig["currency"],
                "transaction_date": orig["transaction_date"],
            },
            {
                "transaction_id": disputed_id,
                "role": "DUPLICATE_DISPUTED",
                "amount": disp["amount"],
                "currency": disp["currency"],
                "transaction_date": disp["transaction_date"],
            },
        ],
        "description": state["description"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    existing.append(record)
    cases_file.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return case_id


def _is_cancel(norm_msg: str) -> bool:
    tokens = set(re.findall(r"[a-z]+", norm_msg))
    return norm_msg in CANCEL_WORDS or bool(tokens & {"cancel", "abort", "quit"})


def _is_confirm(norm_msg: str) -> bool:
    clean = re.sub(r"[^\w\s]", "", norm_msg).strip()
    return clean in CONFIRM_WORDS or any(
        phrase in clean for phrase in ("yes confirm", "i confirm", "confirm and submit", "looks good")
    )


def handle_turn(
    message: str,
    state: dict[str, Any] | None,
    *,
    customer_id: str,
    storage_dir: str | Path,
) -> dict[str, Any]:
    """Process one conversational turn for a duplicate charge dispute."""
    st_data: dict[str, Any] = dict(state or {})
    storage_path = Path(storage_dir)
    customer_txns = _load_transactions(customer_id)
    txn_map = {t["transaction_id"]: t for t in customer_txns}

    norm_msg = _normalize_text(message)

    # 1. Handle already completed intake (idempotent confirmation check)
    if st_data.get("stage") == "completed" and st_data.get("case_id"):
        if _is_confirm(norm_msg):
            return {
                "reply": (
                    f"Your duplicate charge dispute is already submitted with reference {st_data['case_id']} "
                    f"(Status: PENDING_REVIEW). No duplicate case was created."
                ),
                "state": st_data,
                "status": "completed",
                "case_id": st_data["case_id"],
            }
        return {
            "reply": (
                f"This intake is already completed under reference {st_data['case_id']}. "
                "Start a new intake if you need to report another duplicate charge."
            ),
            "state": st_data,
            "status": "completed",
            "case_id": st_data["case_id"],
        }

    # 2. Global cancellation check before case creation
    if _is_cancel(norm_msg):
        st_data["stage"] = "cancelled"
        return {
            "reply": "Your duplicate charge dispute intake has been cancelled. No case was saved.",
            "state": st_data,
            "status": "cancelled",
            "case_id": None,
        }

    stage = st_data.get("stage", "match_candidates")

    # 3. Handle explicit confirmation or correction when awaiting confirmation
    if stage == "awaiting_confirmation":
        if _is_confirm(norm_msg):
            case_id = _save_case(st_data, txn_map, customer_id, storage_path)
            st_data["case_id"] = case_id
            st_data["stage"] = "completed"
            return {
                "reply": (
                    f"Your duplicate charge dispute has been submitted and saved as PENDING_REVIEW.\n"
                    f"Case Reference: {case_id}\n"
                    f"Original Charge: {st_data['original_txn_id']}\n"
                    f"Disputed Duplicate Charge: {st_data['disputed_txn_id']}"
                ),
                "state": st_data,
                "status": "completed",
                "case_id": case_id,
            }

        # Check if user wants to change which charge is disputed, change pair, or update description
        mentioned_ids = _extract_txn_ids(message)
        if len(mentioned_ids) >= 2:
            if mentioned_ids[0] == mentioned_ids[1]:
                return {
                    "reply": (
                        f"You selected {mentioned_ids[0]} twice. Please provide two different transaction IDs "
                        "that represent the duplicate purchase."
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }
            if all(tid in txn_map for tid in mentioned_ids[:2]):
                st_data["first_txn_id"] = mentioned_ids[0]
                st_data["second_txn_id"] = mentioned_ids[1]
                st_data.pop("disputed_txn_id", None)
                st_data.pop("original_txn_id", None)
                st_data["stage"] = "select_disputed"
                return {
                    "reply": (
                        f"Updated pair to {mentioned_ids[0]} and {mentioned_ids[1]}. "
                        f"Which of these two charges ({mentioned_ids[0]} or {mentioned_ids[1]}) do you want to dispute as the duplicate?"
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

        if len(mentioned_ids) == 1 and mentioned_ids[0] in {st_data.get("first_txn_id"), st_data.get("second_txn_id")}:
            new_disp = mentioned_ids[0]
            new_orig = (
                st_data["second_txn_id"]
                if new_disp == st_data["first_txn_id"]
                else st_data["first_txn_id"]
            )
            st_data["disputed_txn_id"] = new_disp
            st_data["original_txn_id"] = new_orig
            draft = _build_draft(st_data, txn_map)
            return {
                "reply": f"Updated disputed charge to {new_disp}.\n\n{draft}",
                "state": st_data,
                "status": "awaiting_confirmation",
                "case_id": None,
            }

        if any(w in norm_msg for w in ("description", "reason", "note", "explain")) or norm_msg.startswith("actually"):
            cleaned_desc = re.sub(
                r"^(?:actually[,\s]*|change description to[:\s]*|update note to[:\s]*)",
                "",
                message.strip(),
                flags=re.IGNORECASE,
            ).strip()
            if cleaned_desc and cleaned_desc.lower() not in REJECT_WORDS:
                st_data["description"] = cleaned_desc
                draft = _build_draft(st_data, txn_map)
                return {
                    "reply": f"Updated your description.\n\n{draft}",
                    "state": st_data,
                    "status": "awaiting_confirmation",
                    "case_id": None,
                }

        if norm_msg in REJECT_WORDS or "change" in norm_msg or "edit" in norm_msg:
            st_data["stage"] = "select_pair"
            st_data.pop("first_txn_id", None)
            st_data.pop("second_txn_id", None)
            st_data.pop("disputed_txn_id", None)
            st_data.pop("original_txn_id", None)
            candidates = [txn_map[tid] for tid in st_data.get("candidate_ids", []) if tid in txn_map]
            listing = "\n".join(_format_txn(t) for t in candidates) if candidates else "\n".join(_format_txn(t) for t in customer_txns)
            return {
                "reply": (
                    "Sure, let's revise the selection. Which two charges represent the same purchase?\n"
                    f"{listing}"
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        return {
            "reply": (
                "Please reply 'confirm' to submit the draft above, tell me what you would like to change "
                "(e.g., a different disputed transaction ID or description), or reply 'cancel' to discard."
            ),
            "state": st_data,
            "status": "awaiting_confirmation",
            "case_id": None,
        }

    # 4. Stage: Match candidate transactions from customer records
    if stage == "match_candidates":
        matches = _match_candidates(message, customer_txns)
        if not matches:
            all_listing = "\n".join(_format_txn(t) for t in customer_txns)
            return {
                "reply": (
                    "I could not find a specific match from that description in your recent transactions. "
                    "Here are your posted charges—please tell me the merchant or the two transaction IDs that are duplicates:\n"
                    f"{all_listing}"
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        st_data["candidate_ids"] = [t["transaction_id"] for t in matches]
        if "initial_note" not in st_data:
            st_data["initial_note"] = message.strip()

        # Check if user already supplied two distinct valid IDs in the very first message
        mentioned_ids = _extract_txn_ids(message)
        if len(mentioned_ids) >= 2:
            if mentioned_ids[0] == mentioned_ids[1]:
                st_data["first_txn_id"] = mentioned_ids[0]
                st_data["stage"] = "select_pair"
                return {
                    "reply": (
                        f"You entered {mentioned_ids[0]} twice. A duplicate dispute requires two distinct charges. "
                        f"I kept {mentioned_ids[0]} as the first charge—which different transaction ID is the second charge?"
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }
            if all(tid in txn_map for tid in mentioned_ids[:2]):
                st_data["first_txn_id"] = mentioned_ids[0]
                st_data["second_txn_id"] = mentioned_ids[1]
                st_data["stage"] = "select_disputed"
                return {
                    "reply": (
                        f"Got it—you selected {mentioned_ids[0]} and {mentioned_ids[1]} as the same purchase. "
                        f"Which one should be disputed as the duplicate charge ({mentioned_ids[0]} or {mentioned_ids[1]})?"
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

        st_data["stage"] = "select_pair"
        listing = "\n".join(_format_txn(t) for t in matches)
        return {
            "reply": (
                f"I found {len(matches)} matching charges on your account:\n"
                f"{listing}\n\n"
                "Which two charges represent the same purchase? (You can provide both transaction IDs, or one at a time.)"
            ),
            "state": st_data,
            "status": "collecting",
            "case_id": None,
        }

    # 5. Stage: Select two distinct charges representing the same purchase
    if stage == "select_pair":
        mentioned_ids = _extract_txn_ids(message)
        first_id = st_data.get("first_txn_id")

        if not mentioned_ids:
            # Allow user to re-search if they mention a new merchant/amount/date
            new_matches = _match_candidates(message, customer_txns)
            if new_matches and [t["transaction_id"] for t in new_matches] != st_data.get("candidate_ids"):
                st_data["candidate_ids"] = [t["transaction_id"] for t in new_matches]
                st_data.pop("first_txn_id", None)
                listing = "\n".join(_format_txn(t) for t in new_matches)
                return {
                    "reply": (
                        f"Here are the matching charges for your updated search:\n{listing}\n\n"
                        "Which two charges represent the same purchase?"
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

            prompt_target = (
                f"Please enter the second transaction ID (different from {first_id})."
                if first_id
                else "Please provide the two transaction IDs (for example, TXN2001 and TXN2002) that represent the same purchase."
            )
            return {
                "reply": f"I didn't catch a valid transaction ID. {prompt_target}",
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        # Validate that all mentioned IDs belong to this customer
        invalid_ids = [tid for tid in mentioned_ids if tid not in txn_map]
        if invalid_ids:
            return {
                "reply": (
                    f"Transaction {', '.join(invalid_ids)} was not found in your account records. "
                    "Please choose from your listed transactions."
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        # Case A: User has not selected a first transaction yet
        if not first_id:
            if len(mentioned_ids) == 1:
                st_data["first_txn_id"] = mentioned_ids[0]
                return {
                    "reply": (
                        f"I've noted {mentioned_ids[0]} as the first charge. "
                        "Which second charge represents the same purchase?"
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

            # Two or more IDs provided at once
            first_cand, second_cand = mentioned_ids[0], mentioned_ids[1]
            if first_cand == second_cand:
                st_data["first_txn_id"] = first_cand
                return {
                    "reply": (
                        f"You selected {first_cand} twice. Please select a different second charge "
                        f"to pair with {first_cand}."
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

            t1, t2 = txn_map[first_cand], txn_map[second_cand]
            if t1["merchant"] != t2["merchant"] or t1["amount"] != t2["amount"]:
                return {
                    "reply": (
                        f"{first_cand} ({t1['merchant']}, {t1['currency']} {t1['amount']}) and "
                        f"{second_cand} ({t2['merchant']}, {t2['currency']} {t2['amount']}) do not have the same merchant and amount. "
                        "Please select two matching charges from the same purchase."
                    ),
                    "state": st_data,
                    "status": "collecting",
                    "case_id": None,
                }

            st_data["first_txn_id"] = first_cand
            st_data["second_txn_id"] = second_cand
            st_data["stage"] = "select_disputed"
            return {
                "reply": (
                    f"Both {first_cand} and {second_cand} ({t1['merchant']}, {t1['currency']} {t1['amount']}) are selected.\n"
                    f"Which charge do you want to dispute as the duplicate ({first_cand} or {second_cand})?"
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        # Case B: First transaction is already retained; clarifying the second
        second_cand = mentioned_ids[0]
        if second_cand == first_id:
            return {
                "reply": (
                    f"You already selected {first_id} as the first charge. "
                    f"Please choose a different second charge so we can compare the pair."
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        t1, t2 = txn_map[first_id], txn_map[second_cand]
        if t1["merchant"] != t2["merchant"] or t1["amount"] != t2["amount"]:
            return {
                "reply": (
                    f"{second_cand} ({t2['merchant']}, {t2['currency']} {t2['amount']}) does not match "
                    f"{first_id} ({t1['merchant']}, {t1['currency']} {t1['amount']}). "
                    f"Please pick a different second charge that matches {first_id}."
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        st_data["second_txn_id"] = second_cand
        st_data["stage"] = "select_disputed"
        return {
            "reply": (
                f"Got it—paired {first_id} with {second_cand} ({t1['merchant']}, {t1['currency']} {t1['amount']}).\n"
                f"Which of the two charges do you want to dispute as the duplicate ({first_id} or {second_cand})?"
            ),
            "state": st_data,
            "status": "collecting",
            "case_id": None,
        }

    # 6. Stage: Capture which of the two selected charges is the disputed duplicate
    if stage == "select_disputed":
        first_id = st_data["first_txn_id"]
        second_id = st_data["second_txn_id"]
        mentioned_ids = _extract_txn_ids(message)

        chosen_disputed: str | None = None
        if len(mentioned_ids) == 1 and mentioned_ids[0] in {first_id, second_id}:
            chosen_disputed = mentioned_ids[0]
        elif "second" in norm_msg or "later" in norm_msg or "last" in norm_msg:
            chosen_disputed = second_id
        elif "first" in norm_msg or "earlier" in norm_msg:
            chosen_disputed = first_id

        if not chosen_disputed:
            return {
                "reply": (
                    f"Please specify which charge is the duplicate you want to dispute: "
                    f"{first_id} or {second_id}."
                ),
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        original_id = second_id if chosen_disputed == first_id else first_id
        st_data["disputed_txn_id"] = chosen_disputed
        st_data["original_txn_id"] = original_id
        st_data["stage"] = "collect_description"
        return {
            "reply": (
                f"Understood: {original_id} will be recorded as your valid original charge, and "
                f"{chosen_disputed} will be disputed as the duplicate charge.\n"
                "Please provide a brief description of what happened (for example, 'Card was swiped twice for one coffee order')."
            ),
            "state": st_data,
            "status": "collecting",
            "case_id": None,
        }

    # 7. Stage: Collect description before showing draft
    if stage == "collect_description":
        desc = message.strip()
        if len(desc) < 4:
            return {
                "reply": "Please provide a short sentence describing the duplicate charge so we can include it in your case.",
                "state": st_data,
                "status": "collecting",
                "case_id": None,
            }

        st_data["description"] = desc
        st_data["stage"] = "awaiting_confirmation"
        draft = _build_draft(st_data, txn_map)
        return {
            "reply": draft,
            "state": st_data,
            "status": "awaiting_confirmation",
            "case_id": None,
        }

    # Fallback reset if state somehow becomes inconsistent
    st_data["stage"] = "match_candidates"
    return {
        "reply": "Let's start fresh—tell me about the duplicate charge you want to dispute.",
        "state": st_data,
        "status": "collecting",
        "case_id": None,
    }
