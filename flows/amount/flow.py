"""Conversation handler for incorrect posted amounts."""

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from .store import read_case, save_case

TRANSACTION_ID = re.compile(r"\bTXN\d+\b", re.IGNORECASE)
CASE_ID = re.compile(r"\bAMOUNT-[A-F0-9]{12}\b", re.IGNORECASE)
AMOUNT = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?(?![\w]|[.,]\d)")
CONFIRMATIONS = {"confirm", "confirm dispute", "submit", "submit dispute", "yes", "yes, confirm"}
CANCELLATIONS = {"cancel", "cancel dispute", "cancel intake", "stop"}


def _result(reply, state, case_id=None):
    return {"reply": reply, "state": state, "status": state["status"], "case_id": case_id}


def _load_transactions():
    path = Path(__file__).with_name("data") / "transactions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _charge_label(charge):
    return (
        f"{charge['id']} · {charge['merchant']} · "
        f"{charge['currency']} {Decimal(charge['amount']):,.2f} · {charge['date']}"
    )


def _amounts(message):
    values = []
    for match in AMOUNT.finditer(message):
        raw = match.group(0).replace(",", "")
        try:
            value = Decimal(raw)
        except InvalidOperation:
            continue
        if value >= 0:
            values.append(value)
    return values


def _claimed_amount(message):
    """Prefer amounts explicitly introduced as agreed; otherwise use the first amount."""
    agreed = re.search(
        r"\b(?:agreed|expected|thought|quote(?:d)?|offered)\b.{0,40}?("
        r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
        r")",
        message,
        re.IGNORECASE,
    )
    if agreed:
        try:
            return Decimal(agreed.group(1).replace(",", ""))
        except InvalidOperation:
            pass
    values = _amounts(message)
    return values[0] if values else None


def _parse_amount(message):
    values = _amounts(message)
    if not values:
        return None
    # In a correction like "Actually, I agreed to 1600", take the mentioned agreed amount.
    return _claimed_amount(message) or values[0]


def _draft(state, charge):
    posted = Decimal(charge["amount"])
    claimed = Decimal(state["claimed_amount"])
    discrepancy = abs(posted - claimed)
    state.setdefault("case_id", f"AMOUNT-{uuid4().hex[:12].upper()}")
    state.update(status="awaiting_confirmation", step="review")
    state["discrepancy"] = format(discrepancy, "f")
    return _result(
        "Draft dispute\n"
        f"Charge: {_charge_label(charge)}\n"
        f"Reason: Incorrect amount\n"
        f"Posted amount: {charge['currency']} {posted:,.2f}\n"
        f"Claimed/agreed amount: {charge['currency']} {claimed:,.2f}\n"
        f"Discrepancy: {charge['currency']} {discrepancy:,.2f}\n\n"
        "Type confirm to save, change amount or change charge to edit, or cancel.",
        state,
    )


def _case_reply(case):
    charge = case["transaction"]
    currency = charge["currency"]
    discrepancy = Decimal(case["discrepancy"])
    return (
        f"Case {case['case_id']} is {case['status']} for {_charge_label(charge)}. "
        f"Reason: Incorrect amount. Discrepancy: {currency} {discrepancy:,.2f}."
    )


def _match_charge(message, charges):
    ids = set(TRANSACTION_ID.findall(message.upper()))
    if ids:
        matches = [charge for charge in charges if charge["id"] in ids]
        return matches, True

    normalized = " ".join(message.casefold().split())
    amounts = set(_amounts(message))
    matches = []
    for charge in charges:
        merchant_match = charge["merchant"].casefold() in normalized
        amount_match = Decimal(charge["amount"]) in amounts
        if merchant_match or amount_match:
            matches.append(charge)

    # If both the agreed and posted amounts are present, prefer the exact posted charge.
    posted_matches = [charge for charge in charges if Decimal(charge["amount"]) in amounts]
    if len(posted_matches) == 1:
        return posted_matches, True
    return matches, False


def handle_turn(message, state, *, customer_id, storage_dir):
    message = (message or "").strip()
    command = " ".join(message.casefold().split()).rstrip(".!?")
    storage_dir = Path(storage_dir)

    if state.get("customer_id") == customer_id:
        state = json.loads(json.dumps(state))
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
        return _result("This intake was cancelled. Start a new intake to dispute an amount.", state)

    transactions = [t for t in _load_transactions() if t["customer_id"] == customer_id]

    if command == "change charge":
        state = {"customer_id": customer_id, "status": "collecting", "step": "charge"}
        return _result(
            "Which posted charge is incorrect? Enter its transaction ID, merchant, or posted amount.",
            state,
        )
    if command == "change amount":
        state.update(status="collecting", step="claimed")
        state.pop("claimed_amount", None)
        state.pop("discrepancy", None)
        return _result("What amount did you agree to pay?", state)

    if state["status"] == "awaiting_confirmation":
        if command in CONFIRMATIONS:
            charge = next(t for t in transactions if t["id"] == state["transaction_id"])
            posted = Decimal(charge["amount"])
            claimed = Decimal(state["claimed_amount"])
            case = save_case(storage_dir, {
                "case_id": state.setdefault("case_id", f"AMOUNT-{uuid4().hex[:12].upper()}"),
                "feature": "amount",
                "customer_id": customer_id,
                "transaction": charge,
                "reason": "incorrect_amount",
                "posted_amount": format(posted, "f"),
                "claimed_amount": format(claimed, "f"),
                "discrepancy": format(abs(posted - claimed), "f"),
                "status": "PENDING_REVIEW",
            })
            state.update(status="completed", step="completed")
            return _result(_case_reply(case), state, case["case_id"])

        amount = _parse_amount(message)
        if amount is not None:
            state["claimed_amount"] = format(amount, "f")
            charge = next(t for t in transactions if t["id"] == state["transaction_id"])
            return _draft(state, charge)
        return _draft(state, next(t for t in transactions if t["id"] == state["transaction_id"]))

    if state["step"] == "charge":
        matches, used_id = _match_charge(message, transactions)
        if not matches:
            return _result(
                "I couldn't find that charge in your records. Enter its transaction ID, merchant, or posted amount.",
                state,
            )
        if len(matches) > 1:
            labels = "\n".join(_charge_label(charge) for charge in matches)
            state["candidates"] = [charge["id"] for charge in matches]
            return _result(f"More than one charge matched. Enter the transaction ID:\n{labels}", state)

        charge = matches[0]
        state.pop("candidates", None)
        state.update(step="claimed", transaction_id=charge["id"])
        claimed = _claimed_amount(message)
        if claimed is not None:
            state["claimed_amount"] = format(claimed, "f")
            return _draft(state, charge)
        return _result(
            f"I found {_charge_label(charge)}. What amount did you agree to pay?",
            state,
        )

    if state["step"] == "claimed":
        claimed = _parse_amount(message)
        if claimed is None:
            return _result("Enter a valid amount, for example 1500 or ₹1,500.", state)
        charge = next(t for t in transactions if t["id"] == state["transaction_id"])
        state["claimed_amount"] = format(claimed, "f")
        return _draft(state, charge)

    return _result("Tell me which charge was posted incorrectly.", state)
