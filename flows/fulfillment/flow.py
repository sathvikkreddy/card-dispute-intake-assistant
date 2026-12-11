"""Conversation handler for a missing refund or goods/services that never arrived."""

import calendar
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from .store import read_case, save_case

DATA_DIR = Path(__file__).with_name("data")
TRANSACTION_ID = re.compile(r"\bTXN\d+\b", re.IGNORECASE)
CASE_ID = re.compile(r"\bFULFILLMENT-[A-F0-9]{12}\b", re.IGNORECASE)

REFUND_WORDS = re.compile(r"\b(refund\w*|reimburse\w*|money back|returned|return)\b")
DELIVERY_WORDS = re.compile(
    r"\b(order\w*|deliver\w*|arriv\w*|ship\w*|courier|parcel|package|goods|item|service)\b"
    r"|never (came|received)|not received|didn'?t (come|receive)"
)
QUESTION_START = re.compile(
    r"^(how|what|when|why|where|which|who|should|can|could|do|does|is|are|will|would)\b"
)

CONFIRMATIONS = {"confirm", "yes", "yes confirm", "yes, confirm", "submit", "confirm dispute", "submit dispute"}
CANCELLATIONS = {"cancel", "cancel dispute", "cancel intake", "stop"}

REASONS = {
    "refund_not_received": {
        "label": "Promised refund not received",
        "date_field": "promised_refund_date",
        "date_label": "Promised refund date",
        "date_prompt": "On what date did the merchant promise the refund? For example, 2026-11-30.",
        "guidance_id": "GUIDE-REFUND",
    },
    "goods_not_received": {
        "label": "Goods or services not received",
        "date_field": "expected_delivery_date",
        "date_label": "Expected delivery date",
        "date_prompt": "What was the expected delivery date? For example, 2026-11-30.",
        "guidance_id": "GUIDE-DELIVERY",
    },
}
REASON_PROMPT = (
    "Is this about a refund the merchant promised but never sent, or an order or service "
    "that never arrived? Reply refund or delivery."
)
REVIEW_FOOTER = "Type confirm to save, or change date, change purchase, change reason, or cancel."

MONTHS = {name.casefold(): number for number, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.casefold(): number for number, name in enumerate(calendar.month_abbr) if name})
MONTHS["sept"] = 9
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
NUMERIC_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\.?,?(?:\s+(\d{{4}}))?\b")
MONTH_DAY = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b,?(?:\s+(\d{{4}}))?")


def _today():
    return date.today()


def _load(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _result(reply, state, case_id=None):
    return {"reply": reply, "state": state, "status": state["status"], "case_id": case_id}


def _new_state(customer_id):
    return {"customer_id": customer_id, "status": "collecting", "step": "reason"}


def _normalize(message):
    return " ".join(message.casefold().split()).rstrip(".!")


def _purchase_label(purchase):
    return (
        f"{purchase['id']} · {purchase['merchant']} · "
        f"{purchase['currency']} {Decimal(purchase['amount']):,.2f} · {purchase['date']}"
    )


def _is_question(message, command):
    return message.endswith("?") or bool(QUESTION_START.match(command))


def _detect_reason(command):
    if REFUND_WORDS.search(command):
        return "refund_not_received"
    if DELIVERY_WORDS.search(command):
        return "goods_not_received"
    return None


def _find_purchases(message, purchases):
    """Return (matches, used_id). Only the current customer's purchases are searched."""
    ids = set(TRANSACTION_ID.findall(message.upper()))
    if ids:
        return [p for p in purchases if p["id"] in ids], True
    text = " ".join(message.casefold().split())
    return [p for p in purchases if p["merchant"].casefold() in text], False


def _parse_date(message, purchase_date):
    """Return (date, error). (None, None) means the message contains no date."""
    found = None
    if match := ISO_DATE.search(message):
        year, month, day = match.groups()
        found = (year, month, day)
    elif match := NUMERIC_DATE.search(message):
        day, month, year = match.groups()
        found = (year, month, day)
    elif match := DAY_MONTH.search(message.casefold()):
        day, month, year = match.groups()
        found = (year, MONTHS[month], day)
    elif match := MONTH_DAY.search(message.casefold()):
        month, day, year = match.groups()
        found = (year, MONTHS[month], day)
    if not found:
        return None, None

    year, month, day = found
    try:
        if year:
            return date(int(year), int(month), int(day)), None
        guess = date(purchase_date.year, int(month), int(day))
        if guess < purchase_date:
            guess = date(purchase_date.year + 1, int(month), int(day))
        return guess, None
    except ValueError:
        return None, "That isn't a valid calendar date."


def _guidance_reply(command, state, guidance):
    reason = _detect_reason(command) or state.get("reason")
    records = [g for g in guidance if g["reason"] == reason] if reason else guidance
    viewed = state.setdefault("guidance_viewed", [])
    for record in records:
        if record["id"] not in viewed:
            viewed.append(record["id"])
    return "\n\n".join(f"{g['title']} ({g['id']}): {g['text']}" for g in records)


def _missing(state):
    for slot in ("reason", "purchase_id", "date"):
        if not state.get(slot):
            return slot
    return None


def _fill(message, command, state, purchases, *, allow_date):
    """Fill whatever missing slots the message provides. Return (notes, purchase options)."""
    notes, options = [], None
    if not state.get("reason"):
        state["reason"] = _detect_reason(command)

    if not state.get("purchase_id"):
        matches, used_id = _find_purchases(message, purchases)
        if len(matches) == 1:
            state["purchase_id"] = matches[0]["id"]
        elif len(matches) > 1:
            notes.append("More than one purchase matched.")
            options = matches
        elif used_id:
            notes.append("I couldn't find that purchase in your records.")

    purchase = next((p for p in purchases if p["id"] == state.get("purchase_id")), None)
    if allow_date and purchase and state.get("reason") and not state.get("date"):
        purchase_date = date.fromisoformat(purchase["date"])
        parsed, error = _parse_date(message, purchase_date)
        label = REASONS[state["reason"]]["date_label"]
        if error:
            notes.append(error)
        elif parsed and parsed < purchase_date:
            notes.append(f"The {label.lower()} can't be before the purchase date, {purchase['date']}.")
        elif parsed and parsed > _today():
            notes.append(
                f"{parsed.isoformat()} hasn't passed yet. You can dispute the charge once that date "
                "has passed. Enter a past date, or type cancel."
            )
        elif parsed:
            state["date"] = parsed.isoformat()
    return notes, options


def _prompt(state, purchases, options=None):
    """Ask for the next missing slot, or show the draft when nothing is missing."""
    slot = _missing(state)
    state["step"] = slot or "review"
    if slot == "reason":
        return REASON_PROMPT
    if slot == "purchase_id":
        listed = options or purchases
        lines = "\n".join(_purchase_label(p) for p in listed)
        return f"Which purchase is this about? Enter its transaction ID:\n{lines}"
    if slot == "date":
        return REASONS[state["reason"]]["date_prompt"]
    return None


def _draft(state, purchase, guidance):
    reason = REASONS[state["reason"]]
    record = next(g for g in guidance if g["id"] == reason["guidance_id"])
    state.setdefault("case_id", f"FULFILLMENT-{uuid4().hex[:12].upper()}")
    state.update(status="awaiting_confirmation", step="review")
    return (
        "Draft dispute\n"
        f"Purchase: {_purchase_label(purchase)}\n"
        f"Item: {purchase['item']}\n"
        f"Reason: {reason['label']}\n"
        f"{reason['date_label']}: {state['date']}\n"
        f"Guidance: {record['title']} ({record['id']}): {record['text']}\n\n"
        f"{REVIEW_FOOTER}"
    )


def _case_reply(case):
    reason = REASONS[case["reason"]]
    return (
        f"Case {case['case_id']} is {case['status']} for {_purchase_label(case['purchase'])}. "
        f"Reason: {reason['label']}. {reason['date_label']}: {case[reason['date_field']]}."
    )


def _respond(notes, state, purchases, guidance, options=None):
    """Join notes with the next prompt or the draft, and set the status."""
    prompt = _prompt(state, purchases, options)
    if prompt is None:
        purchase = next(p for p in purchases if p["id"] == state["purchase_id"])
        prompt = _draft(state, purchase, guidance)
    else:
        state["status"] = "collecting"
    return _result("\n\n".join([*notes, prompt]), state)


def _save(state, purchase, customer_id, storage_dir):
    reason = REASONS[state["reason"]]
    case = save_case(storage_dir, {
        "case_id": state["case_id"],
        "feature": "fulfillment",
        "customer_id": customer_id,
        "status": "PENDING_REVIEW",
        "reason": state["reason"],
        "purchase": purchase,
        reason["date_field"]: state["date"],
        "guidance_id": reason["guidance_id"],
        "guidance_viewed": state.get("guidance_viewed", []),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    state.update(status="completed", step="completed")
    return _result(_case_reply(case), state, case["case_id"])


def _review(message, command, state, purchases, guidance, customer_id, storage_dir):
    purchase = next(p for p in purchases if p["id"] == state["purchase_id"])
    if command in CONFIRMATIONS:
        return _save(state, purchase, customer_id, storage_dir)
    if _is_question(message, command):
        answer = _guidance_reply(command, state, guidance)
        return _result(f"{answer}\n\n{REVIEW_FOOTER}", state)

    # Any correction invalidates the draft, so a fresh confirmation is required.
    if command == "change date":
        state.pop("date")
        return _respond([], state, purchases, guidance)
    if command == "change purchase":
        state.pop("purchase_id")
        state.pop("date")
        return _respond([], state, purchases, guidance)
    if command == "change reason":
        state.pop("reason")
        state.pop("date")
        return _respond([], state, purchases, guidance)

    if TRANSACTION_ID.search(message):
        previous = state.pop("purchase_id")
        notes, options = _fill(message, command, state, purchases, allow_date=False)
        if state.get("purchase_id") and state["purchase_id"] != previous:
            state.pop("date")
            return _respond(notes, state, purchases, guidance)
        state["purchase_id"] = previous
        return _result("\n\n".join([*notes, _draft(state, purchase, guidance)]), state)

    previous = state.pop("date")
    notes, _ = _fill(message, command, state, purchases, allow_date=True)
    if state.get("date"):
        return _respond(["Updated the date. Please review the revised draft."], state, purchases, guidance)
    state["date"] = previous
    if not notes:
        notes = ["I didn't catch a change."]
    return _result("\n\n".join([*notes, _draft(state, purchase, guidance)]), state)


def handle_turn(message, state, *, customer_id, storage_dir):
    """Return the reply, next JSON-compatible state, status and optional case ID."""
    message = (message or "").strip()
    command = _normalize(message)
    storage_dir = Path(storage_dir)
    if state.get("customer_id") == customer_id:
        state = json.loads(json.dumps(state))
    else:
        state = _new_state(customer_id)

    purchases = [p for p in _load("purchases.json") if p["customer_id"] == customer_id]
    guidance = _load("guidance.json")

    reference = CASE_ID.search(message)
    if reference:
        case = read_case(storage_dir, reference.group().upper(), customer_id)
        if case:
            return _result(_case_reply(case), state, case["case_id"])
        return _result("I couldn't find that case in your records.", state)

    if state["status"] == "completed":
        return _result(f"Case {state['case_id']} is PENDING_REVIEW.", state, state["case_id"])
    if state["status"] == "cancelled" or command in CANCELLATIONS:
        state = {"customer_id": customer_id, "status": "cancelled"}
        return _result("This intake was cancelled. Start a new intake to dispute a purchase.", state)

    if state["status"] == "awaiting_confirmation":
        return _review(message, command, state, purchases, guidance, customer_id, storage_dir)

    # Collecting. An intervening guidance question is answered without changing any slot,
    # then the reply resumes at the field that is still missing.
    if message and _is_question(message, command):
        answer = _guidance_reply(command, state, guidance)
        return _respond([answer, "Back to your dispute."], state, purchases, guidance)
    if command in CONFIRMATIONS:
        return _respond(["There's nothing to confirm yet."], state, purchases, guidance)

    pending = _missing(state)
    notes, options = _fill(message, command, state, purchases, allow_date=True)
    if message and not notes and _missing(state) == pending:
        if pending == "purchase_id":
            notes.append("I couldn't find that purchase in your records.")
        elif pending == "date":
            notes.append("I couldn't read that as a date.")
    return _respond(notes, state, purchases, guidance, options)
