"""Ledger rules: turn a ParseResult into a ledger change (or a follow-up question).

This is the only module that decides whether an entry is saved
(docs/context/architecture.md, Invariants). Every balance change happens in
the same SQLite transaction as the status change that causes it.
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

import database as db
import replies
from parser import LANGUAGES, CustomerRef, Language, OpenFollowUp, ParseContext, ParseResult, default_language

HIGH_VALUE_LIMIT = 10_000
UNDO_WINDOW = timedelta(seconds=30)
MATCH_THRESHOLD = 80  # name similarity (0-100) needed to count as a match
AMBIGUITY_MARGIN = 8  # candidates within this many points of the best are ambiguous

LEDGER_INTENTS = ("credit", "payment", "mixed")

OutcomeStatus = Literal[
    "saved",
    "info",
    "needs_clarification",
    "pending_amount",
    "needs_confirmation",
    "needs_new_customer",
    "cancelled",
    "undone",
    "nothing_to_undo",
    "unclear",
    "edited",
    "deleted",
    "not_editable",
    "error",
    "created",
    "updated",
    "similar",
]


class Outcome(BaseModel):
    status: OutcomeStatus
    reply: str
    suggestions: list[str] = Field(default_factory=list)
    transaction_id: int | None = None
    changed_customer_id: int | None = None
    change: Literal["credit", "payment"] | None = None


def current_language(conn: sqlite3.Connection) -> Language:
    """The language chosen in the app, else the configured default."""
    chosen = db.get_setting(conn, "language")
    return chosen if chosen in LANGUAGES else default_language()  # type: ignore[return-value]


def set_language(conn: sqlite3.Connection, language: str) -> bool:
    if language not in LANGUAGES:
        return False
    with conn:
        db.set_setting(conn, "language", language)
    return True


def confidence_threshold() -> float:
    try:
        return float(os.getenv("CONFIDENCE_THRESHOLD", "0.7"))
    except ValueError:
        return 0.7


def yes_no(language: Language) -> list[str]:
    return [replies.say("yes", language), replies.say("no", language)]


# ---------------------------------------------------------------------------
# Fuzzy name matching
# ---------------------------------------------------------------------------

_PUNCTUATION = re.compile(r"[^\w\sऀ-ॿ]")


def normalize_name(name: str) -> str:
    return " ".join(_PUNCTUATION.sub(" ", name.lower()).split())


def name_score(spoken: str, customer: dict[str, Any]) -> float:
    spoken_norm = normalize_name(spoken)
    if not spoken_norm:
        return 0.0
    forms = [customer["name"], *customer["aliases"]]
    return max(fuzz.token_sort_ratio(spoken_norm, normalize_name(form)) for form in forms)


def match_customers(spoken: str, customers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Customers that plausibly match the spoken name, best first.

    One result means a confident match. Several mean the name is ambiguous.
    None means no existing customer matches.
    """
    scored = [(name_score(spoken, c), c) for c in customers]
    scored = [(score, c) for score, c in scored if score >= MATCH_THRESHOLD]
    if not scored:
        return []
    scored.sort(key=lambda pair: pair[0], reverse=True)
    best = scored[0][0]
    return [c for score, c in scored if score >= best - AMBIGUITY_MARGIN]


# ---------------------------------------------------------------------------
# Entries
# ---------------------------------------------------------------------------


@dataclass
class Entry:
    """A ledger command being resolved."""

    intent: str  # credit | payment | mixed | balance_check
    spoken_name: str | None
    credit: int | None
    cash: int | None
    total: int | None
    items: list[dict[str, Any]] = field(default_factory=list)
    transcript: str | None = None
    amount_confirmed: bool = False  # shopkeeper chose the amount after a mismatch question

    @classmethod
    def from_parse(cls, result: ParseResult) -> Entry:
        return cls(
            intent=result.intent,
            spoken_name=(result.customer_name or "").strip() or None,
            credit=result.credit_amount,
            cash=result.cash_amount,
            total=result.total_amount,
            items=[item.model_dump() for item in result.items],
            transcript=result.transcript,
        )

    @classmethod
    def from_follow_up(cls, row: dict[str, Any]) -> Entry:
        details = row["details"]
        return cls(
            intent=row["type"],
            spoken_name=details.get("customer_name"),
            credit=details.get("credit_amount"),
            cash=details.get("cash_amount"),
            total=details.get("total_amount"),
            items=row["items"],
            transcript=row["raw_transcript"],
            amount_confirmed=bool(details.get("amount_confirmed", False)),
        )


class BadAmounts(Exception):
    pass


class AmountMismatch(Exception):
    """Item prices add up to something other than the spoken total."""

    def __init__(self, item_sum: int, spoken: int) -> None:
        super().__init__(f"items add up to {item_sum}, spoken {spoken}")
        self.item_sum = item_sum
        self.spoken = spoken


def item_sum(items: list[dict[str, Any]]) -> int | None:
    """Sum of item prices, or None unless every item has a spoken price."""
    if not items or any(item.get("amount") is None for item in items):
        return None
    return sum(int(item["amount"]) for item in items)


def _bill_total(entry: Entry, spoken: int | None) -> int | None:
    """The bill amount: as spoken, else the item sum. Raises on a mismatch."""
    priced = item_sum(entry.items)
    if spoken is None:
        return priced
    if priced is not None and priced != spoken and not entry.amount_confirmed:
        raise AmountMismatch(priced, spoken)
    return spoken


def resolve_amounts(entry: Entry) -> tuple[int, int] | None:
    """Return (credit, cash) for the entry, or None when an amount is missing.

    The backend recomputes mixed entries and does not trust the model's arithmetic.
    When every item has a price and a different total is spoken, AmountMismatch
    is raised so the shopkeeper can choose.
    """
    if entry.intent == "credit":
        credit = _bill_total(entry, entry.credit if entry.credit is not None else entry.total)
        return None if not credit else (credit, 0)
    if entry.intent == "payment":
        cash = entry.cash if entry.cash is not None else entry.total
        return None if not cash else (0, cash)
    # mixed
    total = _bill_total(entry, entry.total)
    if total is not None and entry.cash is not None:
        if entry.cash > total:
            raise BadAmounts
        return total - entry.cash, entry.cash
    if entry.total is not None and entry.cash is not None:
        if entry.cash > entry.total:
            raise BadAmounts
        return entry.total - entry.cash, entry.cash
    if entry.credit is not None and entry.cash is not None:
        return entry.credit, entry.cash
    return None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def build_parse_context(conn: sqlite3.Connection) -> ParseContext:
    """Names and aliases (never balances or phones) plus the open follow-up."""
    customers = [CustomerRef(name=c["name"], aliases=c["aliases"]) for c in db.list_customers(conn)]
    row = db.get_open_follow_up(conn)
    follow_up = None
    if row:
        details = row["details"]
        follow_up = OpenFollowUp(
            status=row["status"],
            question=details.get("question", ""),
            intent=row["type"],
            customer_name=details.get("customer_name"),
            candidates=details.get("candidates", []),
            credit_amount=details.get("credit_amount"),
            cash_amount=details.get("cash_amount"),
            total_amount=details.get("total_amount"),
            items=row["items"],
            # Only a new customer's number, which the shopkeeper just spoke, is ever sent back.
            phone=details.get("phone") if row["type"] == "add_customer" else None,
        )
    return ParseContext(customers=customers, open_follow_up=follow_up)


def apply_parse(
    conn: sqlite3.Connection, result: ParseResult, now: datetime | None = None
) -> Outcome:
    """Apply the ledger rules to one parse result."""
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)
    with conn:
        return _apply(conn, result, now, script)


def _apply(conn: sqlite3.Connection, result: ParseResult, now: datetime, script: Language) -> Outcome:
    # Unclear speech: never save; keep any open question as it is.
    if result.confidence < confidence_threshold():
        return Outcome(status="unclear", reply=replies.unclear(script))

    open_row = db.get_open_follow_up(conn)

    if result.intent == "undo":
        if open_row:
            _close(conn, open_row, "cancelled", now)
            return Outcome(status="cancelled", reply=replies.say("follow_up_cancelled", script))
        return _undo_last(conn, now, script)

    if result.intent == "clarify":
        # The model could not tell what was meant; ask its question, save nothing.
        return Outcome(status="unclear", reply=result.reply or replies.unclear(script))

    # Voice onboarding: "naya customer Mohan, number …" and its haan/nahi read-back.
    if open_row and open_row["type"] == "add_customer" and open_row["status"] == "needs_confirmation" and result.confirmation:
        _close(conn, open_row, "cancelled", now)
        if result.confirmation == "no":
            return Outcome(status="cancelled", reply=replies.say("add_cancelled", script))
        return _create_from_voice(conn, open_row["details"], now)
    if result.intent == "add_customer":
        if open_row:
            _close(conn, open_row, "cancelled", now)
        return _voice_new_customer(conn, result, now, script)

    # Yes/no answers to an open confirmation question.
    if open_row and open_row["status"] in ("needs_confirmation", "needs_new_customer") and result.confirmation:
        entry = Entry.from_follow_up(open_row)
        _close(conn, open_row, "cancelled", now)
        if result.confirmation == "no":
            return Outcome(status="cancelled", reply=replies.say("cancelled", script))
        if open_row["status"] == "needs_new_customer":
            name = _display_name(entry.spoken_name or "")
            customer_id = db.create_customer(conn, name, [name])
            return _resolve(conn, entry, now, script, customer=db.get_customer(conn, customer_id))
        customer = db.get_customer(conn, open_row["customer_id"])
        return _resolve(conn, entry, now, script, customer=customer, high_value_confirmed=True)

    entry = Entry.from_parse(result)

    # Answer to "items add up to ₹230 but you said ₹250 — which is right?"
    if open_row and open_row["details"].get("kind") == "amount_mismatch":
        chosen = entry.total if entry.intent == "mixed" else entry.credit
        if chosen is None:
            chosen = entry.total
        if chosen in open_row["details"].get("options", []):
            stored = Entry.from_follow_up(open_row)
            stored.amount_confirmed = True
            if stored.intent == "mixed":
                stored.total = chosen
            else:
                stored.credit, stored.total = chosen, None
            _close(conn, open_row, "cancelled", now)
            customer = db.get_customer(conn, open_row["customer_id"])
            return _resolve(conn, stored, now, script, customer=customer)

    # Any other command replaces the open question. Follow-up answers come back
    # from the parser as complete, merged entries.
    if open_row:
        _close(conn, open_row, "cancelled", now)

    return _resolve(conn, entry, now, script)


# ---------------------------------------------------------------------------
# Resolution pipeline
# ---------------------------------------------------------------------------


def _resolve(
    conn: sqlite3.Connection,
    entry: Entry,
    now: datetime,
    script: Language,
    *,
    customer: dict[str, Any] | None = None,
    high_value_confirmed: bool = False,
) -> Outcome:
    # 1. Customer.
    if customer is None:
        if not entry.spoken_name:
            return _ask(conn, entry, now, "needs_clarification", replies.say("missing_name", script))
        matches = match_customers(entry.spoken_name, db.list_customers(conn))
        if len(matches) > 1:
            names = [c["name"] for c in matches]
            question = replies.say(
                "which_customer", script, spoken=entry.spoken_name, options=replies.options(names, script)
            )
            return _ask(conn, entry, now, "needs_clarification", question, candidates=names)
        if not matches:
            if entry.intent == "balance_check":
                return Outcome(
                    status="unclear",
                    reply=replies.say("customer_not_found", script, spoken=entry.spoken_name),
                )
            question = replies.say("new_customer", script, spoken=entry.spoken_name)
            return _ask(conn, entry, now, "needs_new_customer", question, suggestions=yes_no(script))
        customer = matches[0]

    # 2. Balance check: read-only, but shown in the feed.
    if entry.intent == "balance_check":
        transaction_id = db.insert_transaction(
            conn,
            customer_id=customer["id"],
            type="balance_check",
            status="info",
            now=db.now_utc_iso(now),
            raw_transcript=entry.transcript,
            details={"balance": customer["balance"]},
        )
        return Outcome(
            status="info",
            reply=replies.say("balance", script, name=customer["name"], balance=customer["balance"]),
            transaction_id=transaction_id,
        )

    # 3. Amounts.
    try:
        amounts = resolve_amounts(entry)
    except BadAmounts:
        return Outcome(status="unclear", reply=replies.say("bad_amounts", script))
    except AmountMismatch as mismatch:
        question = replies.say(
            "amount_mismatch", script, item_sum=mismatch.item_sum, spoken=mismatch.spoken
        )
        options = [mismatch.item_sum, mismatch.spoken]
        return _ask(
            conn, entry, now, "needs_clarification", question,
            customer_id=customer["id"],
            suggestions=[replies.rupees(amount) for amount in options],
            extra={"kind": "amount_mismatch", "options": options},
        )
    if amounts is None:
        key = "ask_amount_payment" if entry.intent == "payment" else "ask_amount_credit"
        question = replies.say(key, script, name=customer["name"])
        return _ask(conn, entry, now, "pending_amount", question, customer_id=customer["id"])
    credit, cash = amounts

    # 4. High value: ask before saving.
    largest = max(credit, cash, credit + cash)
    if largest > HIGH_VALUE_LIMIT and not high_value_confirmed:
        question = replies.say("confirm_high_value", script, amount=largest, name=customer["name"])
        resolved = replace(entry, credit=credit, cash=cash, total=credit + cash)
        return _ask(
            conn, resolved, now, "needs_confirmation", question,
            customer_id=customer["id"], suggestions=yes_no(script),
            extra={"amount_confirmed": True},
        )

    # 5. Save.
    return _save(conn, entry, customer, credit, cash, now, script)


def _save(
    conn: sqlite3.Connection,
    entry: Entry,
    customer: dict[str, Any],
    credit: int,
    cash: int,
    now: datetime,
    script: Language,
) -> Outcome:
    delta = -cash if entry.intent == "payment" else credit
    balance = db.adjust_balance(conn, customer["id"], delta)
    receipt = replies.whatsapp_receipt(
        entry.intent, script, name=customer["name"], credit=credit, cash=cash,
        balance=balance, items=entry.items, date=replies.date_label(now),
    )
    transaction_id = db.insert_transaction(
        conn,
        customer_id=customer["id"],
        type=entry.intent,
        status="saved",
        now=db.now_utc_iso(now),
        credit_amount=credit,
        cash_amount=cash,
        items=entry.items,
        raw_transcript=entry.transcript,
        details={"balance_after": balance, "receipt": receipt},
    )
    return Outcome(
        status="saved",
        reply=replies.saved_reply(entry.intent, script, name=customer["name"], credit=credit, cash=cash, balance=balance),
        transaction_id=transaction_id,
        changed_customer_id=customer["id"],
        change="payment" if entry.intent == "payment" else "credit",
    )


def _ask(
    conn: sqlite3.Connection,
    entry: Entry,
    now: datetime,
    status: str,
    question: str,
    *,
    customer_id: int | None = None,
    candidates: list[str] | None = None,
    suggestions: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> Outcome:
    """Store an open follow-up. It never touches a balance."""
    candidates = candidates or []
    suggestions = suggestions if suggestions is not None else candidates
    transaction_id = db.insert_transaction(
        conn,
        customer_id=customer_id,
        type=entry.intent,
        status=status,
        now=db.now_utc_iso(now),
        credit_amount=entry.credit or 0,
        cash_amount=entry.cash or 0,
        items=entry.items,
        raw_transcript=entry.transcript,
        details={
            "question": question,
            "customer_name": entry.spoken_name,
            "candidates": candidates,
            "suggestions": suggestions,
            "credit_amount": entry.credit,
            "cash_amount": entry.cash,
            "total_amount": entry.total,
            **(extra or {}),
        },
    )
    return Outcome(status=status, reply=question, suggestions=suggestions, transaction_id=transaction_id)


def _close(conn: sqlite3.Connection, row: dict[str, Any], status: str, now: datetime) -> None:
    db.update_transaction(conn, row["id"], db.now_utc_iso(now), status=status)


def _display_name(spoken: str) -> str:
    spoken = " ".join(spoken.split())
    return spoken.title() if spoken.isascii() else spoken


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------


def undo_last(conn: sqlite3.Connection, now: datetime | None = None) -> Outcome:
    """Reverse the most recent saved entry if it was saved in the last 30 seconds."""
    now = now or datetime.now(timezone.utc)
    with conn:
        return _undo_last(conn, now, current_language(conn))


def _undo_last(conn: sqlite3.Connection, now: datetime, script: Language) -> Outcome:
    row = db.get_last_saved_entry(conn)
    if row is None or now - db.parse_iso(row["updated_at"]) > UNDO_WINDOW:
        return Outcome(status="nothing_to_undo", reply=replies.say("nothing_to_undo", script))
    delta = row["cash_amount"] if row["type"] == "payment" else -row["credit_amount"]
    balance = db.adjust_balance(conn, row["customer_id"], delta)
    db.update_transaction(conn, row["id"], db.now_utc_iso(now), status="undone")
    customer = db.get_customer(conn, row["customer_id"])
    return Outcome(
        status="undone",
        reply=replies.say("undone", script, name=customer["name"], balance=balance),
        transaction_id=row["id"],
        changed_customer_id=row["customer_id"],
        change="credit" if row["type"] == "payment" else "payment",
    )


# ---------------------------------------------------------------------------
# Manual edit / delete (dashboard)
# ---------------------------------------------------------------------------


def _balance_delta(entry_type: str, credit: int, cash: int) -> int:
    return -cash if entry_type == "payment" else credit


def edit_transaction(
    conn: sqlite3.Connection,
    transaction_id: int,
    *,
    credit_amount: int | None = None,
    cash_amount: int | None = None,
    now: datetime | None = None,
) -> Outcome:
    """Fix the amounts of a saved entry and apply the balance difference."""
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)
    with conn:
        row = db.get_transaction(conn, transaction_id)
        if not _editable(row):
            return Outcome(status="not_editable", reply=replies.say("not_editable", script))
        credit = row["credit_amount"] if credit_amount is None else credit_amount
        cash = row["cash_amount"] if cash_amount is None else cash_amount
        if row["type"] == "credit":
            cash = 0
        elif row["type"] == "payment":
            credit = 0
        if credit < 0 or cash < 0 or credit + cash == 0:
            return Outcome(status="not_editable", reply=replies.say("bad_amounts", script))

        delta = _balance_delta(row["type"], credit, cash) - _balance_delta(
            row["type"], row["credit_amount"], row["cash_amount"]
        )
        balance = db.adjust_balance(conn, row["customer_id"], delta)
        customer = db.get_customer(conn, row["customer_id"])
        receipt = replies.whatsapp_receipt(
            row["type"], script, name=customer["name"], credit=credit, cash=cash,
            balance=balance, items=row["items"],
            date=replies.date_label(db.parse_iso(row["created_at"])),
        )
        details = row["details"] | {"balance_after": balance, "receipt": receipt, "edited": True}
        db.update_transaction(
            conn, transaction_id, db.now_utc_iso(now),
            credit_amount=credit, cash_amount=cash, details=details,
        )
        return Outcome(
            status="edited",
            reply=replies.say("edited", script, name=customer["name"], balance=balance),
            transaction_id=transaction_id,
            changed_customer_id=customer["id"],
            change=None if delta == 0 else ("credit" if delta > 0 else "payment"),
        )


def delete_transaction(
    conn: sqlite3.Connection, transaction_id: int, now: datetime | None = None
) -> Outcome:
    """Remove a saved entry (soft delete) and reverse its balance change."""
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)
    with conn:
        row = db.get_transaction(conn, transaction_id)
        if not _editable(row):
            return Outcome(status="not_editable", reply=replies.say("not_editable", script))
        delta = -_balance_delta(row["type"], row["credit_amount"], row["cash_amount"])
        balance = db.adjust_balance(conn, row["customer_id"], delta)
        db.update_transaction(conn, transaction_id, db.now_utc_iso(now), status="deleted")
        customer = db.get_customer(conn, row["customer_id"])
        return Outcome(
            status="deleted",
            reply=replies.say("deleted", script, name=customer["name"], balance=balance),
            transaction_id=transaction_id,
            changed_customer_id=customer["id"],
            change="credit" if delta > 0 else "payment",
        )


def _editable(row: dict[str, Any] | None) -> bool:
    return bool(row) and row["status"] == "saved" and row["type"] in LEDGER_INTENTS


# ---------------------------------------------------------------------------
# Manual entry (dashboard keypad)
# ---------------------------------------------------------------------------


def add_manual_entry(
    conn: sqlite3.Connection,
    customer_id: int,
    *,
    entry_type: str,
    credit_amount: int = 0,
    cash_amount: int = 0,
    items: list[dict[str, Any]] | None = None,
    confirmed: bool = False,
    now: datetime | None = None,
) -> Outcome:
    """Save an entry typed by the shopkeeper. Same balance rules and receipt as voice.

    Amounts above ₹10,000 need confirmed=True (the UI asks "pakka?" first).
    """
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)
    if entry_type == "credit":
        cash_amount = 0
    elif entry_type == "payment":
        credit_amount = 0
    valid = (
        (entry_type == "credit" and credit_amount > 0)
        or (entry_type == "payment" and cash_amount > 0)
        or (entry_type == "mixed" and credit_amount > 0 and cash_amount > 0)
    )
    if not valid or credit_amount < 0 or cash_amount < 0:
        return Outcome(status="not_editable", reply=replies.say("bad_amounts", script))

    with conn:
        customer = db.get_customer(conn, customer_id)
        if customer is None:
            return Outcome(status="not_editable", reply=replies.say("not_editable", script))
        largest = max(credit_amount, cash_amount, credit_amount + cash_amount)
        if largest > HIGH_VALUE_LIMIT and not confirmed:
            return Outcome(
                status="needs_confirmation",
                reply=replies.say("confirm_high_value", script, amount=largest, name=customer["name"]),
                suggestions=yes_no(script),
            )
        entry = Entry(
            intent=entry_type,
            spoken_name=customer["name"],
            credit=credit_amount,
            cash=cash_amount,
            total=credit_amount + cash_amount,
            items=items or [],
            transcript=None,
        )
        outcome = _save(conn, entry, customer, credit_amount, cash_amount, now, script)
        row = db.get_transaction(conn, outcome.transaction_id)
        db.update_transaction(
            conn, row["id"], db.now_utc_iso(now), details=row["details"] | {"source": "manual"}
        )
        return outcome


# ---------------------------------------------------------------------------
# Customers: add and edit details (balance only ever changes through entries)
# ---------------------------------------------------------------------------

PHONE_PATTERN = re.compile(r"^[6-9]\d{9}$")


def normalize_phone(phone: str | None) -> str | None:
    """'+91 98765-43210' -> '9876543210'; None/blank -> None. Raises ValueError if not a mobile."""
    if phone is None or not phone.strip():
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not PHONE_PATTERN.fullmatch(digits):
        raise ValueError("Phone must be a 10-digit Indian mobile number")
    return digits


def clean_aliases(name: str, aliases: list[str]) -> list[str]:
    """Trimmed, de-duplicated nicknames; the name itself is always matchable."""
    seen: list[str] = []
    for alias in [name, *aliases]:
        alias = " ".join(alias.split())
        if alias and alias.lower() not in (s.lower() for s in seen):
            seen.append(alias)
    return seen[:12]


def _similar_customers(
    conn: sqlite3.Connection, name: str, aliases: list[str], exclude_id: int | None = None
) -> list[str]:
    customers = [c for c in db.list_customers(conn) if c["id"] != exclude_id]
    similar: list[str] = []
    for spoken in [name, *aliases]:
        for match in match_customers(spoken, customers):
            if match["name"] not in similar:
                similar.append(match["name"])
    return similar


def _phone_owners(conn: sqlite3.Connection, phone: str | None, exclude_id: int | None = None) -> list[str]:
    if not phone:
        return []
    return [c["name"] for c in db.list_customers(conn) if c["phone"] == phone and c["id"] != exclude_id]


class CustomerOutcome(Outcome):
    similar: list[str] = Field(default_factory=list)
    customer_id: int | None = None


def add_customer(
    conn: sqlite3.Connection,
    *,
    name: str,
    phone: str | None,
    aliases: list[str],
    opening_balance: int = 0,
    force: bool = False,
    confirmed: bool = False,
    now: datetime | None = None,
) -> CustomerOutcome:
    """Open a new khata. Warns (status 'similar') unless force=True when the name or
    phone matches an existing customer. An opening balance is saved as a first entry."""
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)
    name = _display_name(name)
    aliases = clean_aliases(name, aliases)
    with conn:
        if not force:
            owners = _phone_owners(conn, phone)
            if owners:
                return CustomerOutcome(
                    status="similar", similar=owners,
                    reply=replies.say("phone_taken", script, options=replies.options(owners, script)),
                )
            similar = _similar_customers(conn, name, aliases)
            if similar:
                return CustomerOutcome(
                    status="similar", similar=similar,
                    reply=replies.say("customer_similar", script, options=replies.options(similar, script)),
                )
        if opening_balance > HIGH_VALUE_LIMIT and not confirmed:
            return CustomerOutcome(
                status="needs_confirmation", suggestions=yes_no(script),
                reply=replies.say("confirm_opening", script, amount=opening_balance),
            )
        customer_id = db.create_customer(conn, name, aliases, phone)
        if opening_balance > 0:
            db.adjust_balance(conn, customer_id, opening_balance)
            db.insert_transaction(
                conn,
                customer_id=customer_id,
                type="credit",
                status="saved",
                now=db.now_utc_iso(now),
                credit_amount=opening_balance,
                items=[{"name": "purana baaki", "quantity": None, "unit": None, "amount": opening_balance}],
                details={"balance_after": opening_balance, "source": "opening"},
            )
        return CustomerOutcome(
            status="created", customer_id=customer_id, changed_customer_id=customer_id,
            change="credit" if opening_balance > 0 else None,
            reply=replies.say("customer_created", script, name=name),
        )


def update_customer(
    conn: sqlite3.Connection,
    customer_id: int,
    *,
    name: str | None = None,
    phone: str | None = None,
    phone_given: bool = False,
    aliases: list[str] | None = None,
    force: bool = False,
) -> CustomerOutcome:
    """Change name, phone or nicknames. Never the balance."""
    script = current_language(conn)
    with conn:
        customer = db.get_customer(conn, customer_id)
        if customer is None:
            return CustomerOutcome(status="not_editable", reply=replies.say("not_editable", script))
        new_name = _display_name(name) if name is not None else customer["name"]
        new_phone = phone if phone_given else customer["phone"]
        new_aliases = clean_aliases(new_name, aliases if aliases is not None else customer["aliases"])
        if not force:
            owners = _phone_owners(conn, new_phone, exclude_id=customer_id) if new_phone != customer["phone"] else []
            if owners:
                return CustomerOutcome(
                    status="similar", similar=owners, customer_id=customer_id,
                    reply=replies.say("phone_taken", script, options=replies.options(owners, script)),
                )
            if new_name != customer["name"]:
                similar = _similar_customers(conn, new_name, [], exclude_id=customer_id)
                if similar:
                    return CustomerOutcome(
                        status="similar", similar=similar, customer_id=customer_id,
                        reply=replies.say("customer_similar", script, options=replies.options(similar, script)),
                    )
        db.update_customer(conn, customer_id, name=new_name, phone=new_phone, aliases=new_aliases)
        return CustomerOutcome(
            status="updated", customer_id=customer_id,
            reply=replies.say("customer_updated", script, name=new_name),
        )


# ---------------------------------------------------------------------------
# Voice onboarding: "naya customer Mohan, number 98765 43210, purana baaki 500"
# ---------------------------------------------------------------------------


def _ask_new_customer(
    conn: sqlite3.Connection, now: datetime, status: str, question: str, details: dict[str, Any],
    suggestions: list[str],
) -> Outcome:
    transaction_id = db.insert_transaction(
        conn,
        customer_id=None,
        type="add_customer",
        status=status,
        now=db.now_utc_iso(now),
        credit_amount=details.get("credit_amount") or 0,
        details={**details, "question": question, "suggestions": suggestions},
    )
    return Outcome(status=status, reply=question, suggestions=suggestions, transaction_id=transaction_id)


def _voice_new_customer(conn: sqlite3.Connection, result: ParseResult, now: datetime, script: Language) -> Outcome:
    """Never creates directly: missing pieces are asked for, then everything is read back for a haan."""
    name = _display_name(result.customer_name or "") or None
    opening = result.credit_amount or 0
    details: dict[str, Any] = {"customer_name": name, "credit_amount": opening or None, "phone": None}

    if not name:
        details["phone"] = result.phone
        return _ask_new_customer(conn, now, "needs_clarification", replies.say("add_ask_name", script), details, [])
    try:
        phone = normalize_phone(result.phone)
    except ValueError:
        return _ask_new_customer(conn, now, "needs_clarification", replies.say("add_bad_phone", script), details, [])
    details["phone"] = phone

    summary = replies.new_account_details(script, name=name, phone=phone, opening=opening)
    owners = _phone_owners(conn, phone)
    similar = _similar_customers(conn, name, [])
    if owners:
        question = replies.say("add_phone_taken", script, options=replies.options(owners, script), details=summary)
    elif similar:
        question = replies.say("add_similar", script, options=replies.options(similar, script), details=summary)
    else:
        question = replies.say("add_confirm", script, details=summary)
    return _ask_new_customer(conn, now, "needs_confirmation", question, details, yes_no(script))


def _create_from_voice(conn: sqlite3.Connection, details: dict[str, Any], now: datetime) -> Outcome:
    """The shopkeeper said haan to the read-back: open the khata exactly as read out."""
    name = details["customer_name"]
    aliases = clean_aliases(name, [])
    customer_id = db.create_customer(conn, name, aliases, details.get("phone"))
    opening = details.get("credit_amount") or 0
    if opening > 0:
        db.adjust_balance(conn, customer_id, opening)
        db.insert_transaction(
            conn,
            customer_id=customer_id,
            type="credit",
            status="saved",
            now=db.now_utc_iso(now),
            credit_amount=opening,
            items=[{"name": "purana baaki", "quantity": None, "unit": None, "amount": opening}],
            details={"balance_after": opening, "source": "opening"},
        )
    return Outcome(
        status="created",
        reply=replies.say("customer_created", current_language(conn), name=name),
        changed_customer_id=customer_id,
        change="credit" if opening > 0 else None,
    )
