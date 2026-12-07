"""Conversation handler for a synthetic unauthorized card charge."""

import json
import re
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from .store import read_case, save_case

TRANSACTION_ID = re.compile(r"\bTXN\d+\b", re.IGNORECASE)
CASE_ID = re.compile(r"\bUNAUTHORIZED-[A-F0-9]{32}\b", re.IGNORECASE)
AMOUNT = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?(?![\w]|[.,]\d)")
CONFIRMATIONS = {"confirm", "confirm dispute", "submit", "submit dispute", "yes, confirm"}
CANCELLATIONS = {"cancel", "cancel dispute"}
LOOKUP_PROMPT = "Which charge do you dispute? Enter its transaction ID, or the merchant and amount."
RETRY_PROMPT = f"I couldn't find that charge in your records. {LOOKUP_PROMPT}"
CANDIDATE_PROMPT = "More than one charge matched. Enter the transaction ID from this list:"


def _result(reply, state, case_id=None):
    return {"reply": reply, "state": state, "status": state["status"], "case_id": case_id}


def _charge_label(charge):
    return (
        f"{charge['id']} · {charge['merchant']} · "
        f"{charge['currency']} {Decimal(charge['amount']):,.2f} · {charge['date']}"
    )


def _matches(message, charges):
    transaction_ids = set(TRANSACTION_ID.findall(message.upper()))
    if transaction_ids:
        return [charge for charge in charges if charge["id"] in transaction_ids]

    normalized = " ".join(message.casefold().split())
    amounts = {Decimal(amount.replace(",", "")) for amount in AMOUNT.findall(message)}
    return [
        charge for charge in charges
        if re.search(rf"\b{re.escape(charge['merchant'].casefold())}\b", normalized)
        and Decimal(charge["amount"]) in amounts
    ]


def _select_charge(message, state, charges):
    if not message:
        return _result(LOOKUP_PROMPT, state)

    candidates = state.get("candidates")
    if candidates:
        charges = [charge for charge in charges if charge["id"] in candidates]
        transaction_ids = set(TRANSACTION_ID.findall(message.upper()))
        matches = [charge for charge in charges if charge["id"] in transaction_ids]
    else:
        matches = _matches(message, charges)

    if candidates and len(matches) != 1:
        labels = "\n".join(_charge_label(charge) for charge in charges)
        return _result(f"Choose one of the listed transaction IDs, or type cancel.\n{labels}", state)
    if not matches:
        return _result(RETRY_PROMPT, state)
    if len(matches) > 1:
        state["candidates"] = [charge["id"] for charge in matches]
        labels = "\n".join(_charge_label(charge) for charge in matches)
        return _result(f"{CANDIDATE_PROMPT}\n{labels}", state)

    charge = matches[0]
    state.pop("candidates", None)
    state.update(step="description", transaction_id=charge["id"])
    return _result(
        f"I found {_charge_label(charge)}. Briefly describe why you don't recognize this charge.",
        state,
    )


def _draft(state, charge):
    state.update(status="awaiting_confirmation", step="review")
    return _result(
        f"Draft dispute\n"
        f"Charge: {_charge_label(charge)}\n"
        f"Reason: Unauthorized charge\n"
        f"Description: {state['description']}\n\n"
        "Type confirm to save, change description or change charge to edit, or cancel.",
        state,
    )


def _case_reply(case):
    return (
        f"Case {case['case_id']} is {case['status']} for "
        f"{_charge_label(case['transaction'])}. Reason: Unauthorized charge."
    )


def handle_turn(message, state, *, customer_id, storage_dir):
    """Return the reply, next JSON-compatible state, status and optional case ID."""
    message = message.strip()
    command = message.casefold().rstrip(".!?")
    storage_dir = Path(storage_dir)
    if state.get("customer_id") == customer_id:
        state = dict(state)
    else:
        state = {"customer_id": customer_id, "status": "collecting", "step": "charge"}

    reference = CASE_ID.search(message)
    if reference:
        case = read_case(storage_dir, reference.group().upper(), customer_id)
        if case:
            return _result(_case_reply(case), state, case["case_id"])
        return _result("I couldn't find that case in your records.", state)

    if state["status"] == "completed":
        case_id = state["case_id"]
        return _result(f"Case {case_id} is PENDING_REVIEW.", state, case_id)
    if state["status"] == "cancelled" or command in CANCELLATIONS:
        state = {"customer_id": customer_id, "status": "cancelled"}
        return _result("This intake was cancelled. Start a new intake to dispute a charge.", state)

    transactions = json.loads(Path(__file__).with_name("transactions.json").read_text(encoding="utf-8"))
    charges = [charge for charge in transactions if charge["customer_id"] == customer_id]

    if command == "change charge":
        state = {"customer_id": customer_id, "status": "collecting", "step": "charge"}
        return _result(LOOKUP_PROMPT, state)
    if state["step"] == "charge":
        return _select_charge(message, state, charges)

    charge = next(charge for charge in charges if charge["id"] == state["transaction_id"])
    if command == "change description":
        state.pop("description", None)
        state.update(status="collecting", step="description")
        return _result("What description should I use for this charge?", state)
    if state["step"] == "description":
        if not message or command in CONFIRMATIONS:
            return _result("Please describe why you don't recognize this charge.", state)
        state["description"] = message
        if "case_id" not in state:
            state["case_id"] = f"UNAUTHORIZED-{uuid4().hex.upper()}"
        return _draft(state, charge)

    if command not in CONFIRMATIONS:
        return _draft(state, charge)

    case = save_case(storage_dir, {
        "case_id": state["case_id"],
        "customer_id": customer_id,
        "transaction": charge,
        "reason": "unauthorized_charge",
        "description": state["description"],
        "status": "PENDING_REVIEW",
    })
    state.update(status="completed", step="completed")
    return _result(_case_reply(case), state, case["case_id"])
