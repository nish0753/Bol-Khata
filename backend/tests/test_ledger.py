"""Ledger rule tests: offline, against a temporary SQLite file."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import database as db
import ledger
import replies
from parser import ParseResult

T0 = datetime(2026, 11, 28, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("REPLY_SCRIPT", "roman")
    monkeypatch.setenv("CONFIDENCE_THRESHOLD", "0.7")


@pytest.fixture
def conn(tmp_path: Path):
    path = tmp_path / "ledger.db"
    db.init_db(path)
    connection = db.get_connection(path)
    yield connection
    connection.close()


def parse(**fields) -> ParseResult:
    data = {"intent": "credit", "confidence": 0.95, "reply": "ok"} | fields
    return ParseResult(**data)


def balance(conn, name: str) -> int:
    return next(c["balance"] for c in db.list_customers(conn) if c["name"] == name)


def transactions(conn) -> list[dict]:
    rows = conn.execute("SELECT id FROM transactions ORDER BY id").fetchall()
    return [db.get_transaction(conn, row["id"]) for row in rows]


# --- fuzzy matching ---------------------------------------------------------


@pytest.mark.parametrize(
    "spoken, expected",
    [
        ("Ramesh chacha", ["Ramesh Chacha"]),
        ("ramesh", ["Ramesh Chacha"]),
        ("Chacha", ["Ramesh Chacha"]),
        ("Rames chacha", ["Ramesh Chacha"]),
        ("Sharma ji", ["Sharma Ji"]),
        ("sharmaji", ["Sharma Ji"]),
        ("Suresh", ["Suresh Yadav"]),
        ("Raju Verma", ["Raju Verma"]),
        ("Raju Kumar", ["Raju Kumar"]),
        ("रमेश चाचा", ["Ramesh Chacha"]),
        ("Mohan", []),
    ],
)
def test_match_single_or_none(conn, spoken, expected) -> None:
    names = [c["name"] for c in ledger.match_customers(spoken, db.list_customers(conn))]
    assert names == expected


def test_raju_is_ambiguous(conn) -> None:
    names = {c["name"] for c in ledger.match_customers("Raju", db.list_customers(conn))}
    assert names == {"Raju Verma", "Raju Kumar"}


# --- saving and balances ------------------------------------------------------


def test_sc1_standard_credit(conn) -> None:
    out = ledger.apply_parse(
        conn,
        parse(customer_name="Ramesh chacha", credit_amount=150, cash_amount=0, items=["cheeni", "tel"],
              transcript="Ramesh chacha ko 150 ka cheeni aur tel udhaar likh do"),
        T0,
    )
    assert out.status == "saved" and out.change == "credit"
    assert balance(conn, "Ramesh Chacha") == 450
    [tx] = transactions(conn)
    assert (tx["type"], tx["credit_amount"], tx["cash_amount"], tx["status"]) == ("credit", 150, 0, "saved")
    assert tx["raw_transcript"].startswith("Ramesh chacha")
    assert "₹150" in tx["details"]["receipt"] and "₹450" in tx["details"]["receipt"]
    # Spoken reply states only the amount added, never the total balance.
    assert "₹150" in out.reply and "₹450" not in out.reply


def test_sc2_mixed_math_recomputed(conn) -> None:
    # The model's credit (999) is wrong; the backend recomputes 200 - 50.
    out = ledger.apply_parse(
        conn, parse(intent="mixed", customer_name="Suresh", total_amount=200, cash_amount=50, credit_amount=999), T0
    )
    assert out.status == "saved"
    [tx] = transactions(conn)
    assert (tx["credit_amount"], tx["cash_amount"]) == (150, 50)
    assert balance(conn, "Suresh Yadav") == 120 + 150


def test_mixed_cash_above_total_is_not_saved(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="mixed", customer_name="Suresh", total_amount=50, cash_amount=80), T0)
    assert out.status == "unclear"
    assert transactions(conn) == []


def test_sc6_payment_reduces_balance(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="payment", customer_name="Ramesh chacha", cash_amount=100), T0)
    assert out.status == "saved" and out.change == "payment"
    assert balance(conn, "Ramesh Chacha") == 200


def test_credit_amount_from_total_when_credit_missing(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Sharma ji", total_amount=90), T0)
    assert balance(conn, "Sharma Ji") == 540


# --- safety rules -------------------------------------------------------------


def test_low_confidence_never_saves(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=150, confidence=0.69), T0)
    assert out.status == "unclear"
    assert out.reply == replies.unclear("hinglish")
    assert transactions(conn) == []
    assert balance(conn, "Ramesh Chacha") == 300


def test_sc3_ambiguous_raju_then_answer(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Raju", credit_amount=80, items=["doodh"]), T0)
    assert out.status == "needs_clarification"
    assert set(out.suggestions) == {"Raju Verma", "Raju Kumar"}
    assert "Raju Verma" in out.reply and "Raju Kumar" in out.reply
    assert (balance(conn, "Raju Verma"), balance(conn, "Raju Kumar")) == (200, 80)
    follow_up = db.get_open_follow_up(conn)
    assert follow_up["customer_id"] is None

    # Context for the parser carries the question and candidates.
    context = ledger.build_parse_context(conn)
    assert context.open_follow_up.candidates == out.suggestions

    # The parser returns the merged entry for the answer "Raju Verma".
    out = ledger.apply_parse(conn, parse(customer_name="Raju Verma", credit_amount=80, items=["doodh"]), T0)
    assert out.status == "saved"
    assert (balance(conn, "Raju Verma"), balance(conn, "Raju Kumar")) == (280, 80)
    assert db.get_open_follow_up(conn) is None
    statuses = [tx["status"] for tx in transactions(conn)]
    assert statuses == ["cancelled", "saved"]


def test_missing_name_asks_whose_khata(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name=None, credit_amount=50), T0)
    assert out.status == "needs_clarification"
    assert out.reply == replies.say("missing_name", "hinglish")


def test_missing_amount_is_pending_then_answered(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", items=["chawal"]), T0)
    assert out.status == "pending_amount"
    assert "kitne rupaye" in out.reply
    assert balance(conn, "Sharma Ji") == 450
    assert db.get_open_follow_up(conn)["customer_id"] is not None

    out = ledger.apply_parse(conn, parse(customer_name="Sharma Ji", credit_amount=150, items=["chawal"]), T0)
    assert out.status == "saved"
    assert balance(conn, "Sharma Ji") == 600


def test_missing_payment_amount_asks_jama(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="payment", customer_name="Ramesh"), T0)
    assert out.status == "pending_amount"
    assert "jama" in out.reply


@pytest.mark.parametrize("answer, expected_balance", [("yes", 450 + 12000), ("no", 450)])
def test_high_value_needs_confirmation(conn, answer, expected_balance) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=12000), T0)
    assert out.status == "needs_confirmation"
    assert out.suggestions == ["Haan", "Nahi"]
    assert "₹12,000" in out.reply
    assert balance(conn, "Sharma Ji") == 450

    out = ledger.apply_parse(conn, parse(intent="credit", confirmation=answer), T0)
    assert out.status == ("saved" if answer == "yes" else "cancelled")
    assert balance(conn, "Sharma Ji") == expected_balance
    assert db.get_open_follow_up(conn) is None


def test_exactly_10000_is_saved_without_confirmation(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=10000), T0)
    assert out.status == "saved"


def test_high_value_payment_needs_confirmation(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="payment", customer_name="Sharma ji", cash_amount=15000), T0)
    assert out.status == "needs_confirmation"


def test_unknown_name_asks_before_creating(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Mohan", credit_amount=60), T0)
    assert out.status == "needs_new_customer"
    assert "Naya khata" in out.reply
    assert len(db.list_customers(conn)) == 5

    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "saved"
    assert balance(conn, "Mohan") == 60
    assert len(db.list_customers(conn)) == 6


def test_unknown_name_declined_creates_nothing(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Mohan", credit_amount=60), T0)
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="no"), T0)
    assert out.status == "cancelled"
    assert len(db.list_customers(conn)) == 5


def test_new_customer_with_high_value_still_confirms_amount(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Mohan", credit_amount=20000), T0)
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "needs_confirmation"
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "saved"
    assert balance(conn, "Mohan") == 20000


def test_existing_name_never_creates_new_customer(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="ramesh chacha", credit_amount=10), T0)
    assert len(db.list_customers(conn)) == 5


def test_new_command_replaces_open_follow_up(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Raju", credit_amount=80), T0)
    out = ledger.apply_parse(conn, parse(intent="payment", customer_name="Ramesh", cash_amount=100), T0)
    assert out.status == "saved"
    assert db.get_open_follow_up(conn) is None


def test_low_confidence_keeps_open_follow_up(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Raju", credit_amount=80), T0)
    ledger.apply_parse(conn, parse(intent="clarify", confidence=0.2), T0)
    assert db.get_open_follow_up(conn)["status"] == "needs_clarification"


# --- balance check ------------------------------------------------------------


def test_sc4_balance_check_is_read_only_feed_item(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="balance_check", customer_name="Sharma ji"), T0)
    assert out.status == "info"
    assert "₹450" in out.reply
    [tx] = transactions(conn)
    assert (tx["type"], tx["status"]) == ("balance_check", "info")
    assert balance(conn, "Sharma Ji") == 450


def test_balance_check_unknown_name_creates_nothing(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="balance_check", customer_name="Mohan"), T0)
    assert out.status == "unclear"
    assert transactions(conn) == []


def test_balance_check_ambiguous_asks(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="balance_check", customer_name="Raju"), T0)
    assert out.status == "needs_clarification"


# --- undo ---------------------------------------------------------------------


def test_sc5_undo_within_30_seconds(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=150), T0)
    out = ledger.apply_parse(conn, parse(intent="undo"), T0 + timedelta(seconds=29))
    assert out.status == "undone"
    assert balance(conn, "Ramesh Chacha") == 300
    assert "₹300" in out.reply
    assert transactions(conn)[0]["status"] == "undone"


def test_undo_payment_restores_balance(conn) -> None:
    ledger.apply_parse(conn, parse(intent="payment", customer_name="Ramesh", cash_amount=100), T0)
    ledger.undo_last(conn, T0 + timedelta(seconds=5))
    assert balance(conn, "Ramesh Chacha") == 300


def test_undo_mixed_reverses_only_credit(conn) -> None:
    ledger.apply_parse(conn, parse(intent="mixed", customer_name="Suresh", total_amount=200, cash_amount=50), T0)
    ledger.undo_last(conn, T0 + timedelta(seconds=5))
    assert balance(conn, "Suresh Yadav") == 120


def test_undo_after_30_seconds_does_nothing(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=150), T0)
    out = ledger.undo_last(conn, T0 + timedelta(seconds=31))
    assert out.status == "nothing_to_undo"
    assert balance(conn, "Ramesh Chacha") == 450


def test_undo_twice_only_reverses_once_per_entry(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=150), T0)
    ledger.undo_last(conn, T0 + timedelta(seconds=5))
    out = ledger.undo_last(conn, T0 + timedelta(seconds=6))
    assert out.status == "nothing_to_undo"
    assert balance(conn, "Ramesh Chacha") == 300


def test_undo_window_counts_from_confirmation(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=12000), T0)
    ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0 + timedelta(seconds=60))
    out = ledger.undo_last(conn, T0 + timedelta(seconds=80))
    assert out.status == "undone"
    assert balance(conn, "Sharma Ji") == 450


def test_undo_with_open_follow_up_cancels_it(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Raju", credit_amount=80), T0)
    out = ledger.apply_parse(conn, parse(intent="undo"), T0)
    assert out.status == "cancelled"
    assert db.get_open_follow_up(conn) is None


def test_undo_with_nothing_saved(conn) -> None:
    assert ledger.undo_last(conn, T0).status == "nothing_to_undo"


# --- replies ------------------------------------------------------------------


def test_indian_rupee_grouping() -> None:
    assert replies.rupees(150) == "₹150"
    assert replies.rupees(12000) == "₹12,000"
    assert replies.rupees(1234567) == "₹12,34,567"
    assert replies.rupees(-300) == "-₹300"


def test_devanagari_replies(conn, monkeypatch) -> None:
    monkeypatch.setenv("REPLY_SCRIPT", "devanagari")
    out = ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=150), T0)
    assert "उधार" in out.reply
    assert "उधार" in transactions(conn)[0]["details"]["receipt"]


def test_parse_context_never_contains_balances(conn) -> None:
    dumped = ledger.build_parse_context(conn).model_dump_json()
    assert "balance" not in dumped
    for c in db.SEED_CUSTOMERS:
        assert c["phone"] not in dumped


# --- itemized bills -------------------------------------------------------------


def item(name, quantity=None, unit=None, amount=None):
    return {"name": name, "quantity": quantity, "unit": unit, "amount": amount}


def test_item_prices_only_total_is_their_sum(conn) -> None:
    # Model left credit empty; the backend uses the item sum.
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", items=[
        item("chini", 1, "kg", 50), item("sarson tel", 1, "l", 180)]), T0)
    assert out.status == "saved"
    [tx] = transactions(conn)
    assert tx["credit_amount"] == 230
    assert tx["items"][0] == {"name": "chini", "quantity": 1.0, "unit": "kg", "amount": 50}
    assert balance(conn, "Sharma Ji") == 680


def test_total_without_item_prices_saves_total(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=230, items=[
        item("chini", 1, "kg"), item("sarson tel", 1, "l")]), T0)
    assert out.status == "saved"
    [tx] = transactions(conn)
    assert tx["credit_amount"] == 230
    assert all(i["amount"] is None for i in tx["items"])


def test_partial_item_prices_with_total_saves_total(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=230, items=[
        item("chini", 1, "kg", 50), item("sarson tel", 1, "l")]), T0)
    assert out.status == "saved"


def test_partial_item_prices_without_total_asks_amount(conn) -> None:
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", items=[
        item("chini", 1, "kg", 50), item("sarson tel", 1, "l")]), T0)
    assert out.status == "pending_amount"


@pytest.mark.parametrize("choice, expected", [(230, 230), (250, 250)])
def test_mismatch_asks_then_saves_chosen_amount(conn, choice, expected) -> None:
    items = [item("chini", 1, "kg", 50), item("sarson tel", 1, "l", 180)]
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=250, items=items), T0)
    assert out.status == "needs_clarification"
    assert out.suggestions == ["₹230", "₹250"]
    assert "₹230" in out.reply and "₹250" in out.reply
    assert transactions(conn)[0]["status"] == "needs_clarification"
    assert balance(conn, "Sharma Ji") == 450

    # The shopkeeper says / taps the amount; the parser returns it merged.
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=choice, items=items), T0)
    assert out.status == "saved"
    assert balance(conn, "Sharma Ji") == 450 + expected
    saved = [t for t in transactions(conn) if t["status"] == "saved"]
    assert saved[0]["credit_amount"] == expected
    assert [i["amount"] for i in saved[0]["items"]] == [50, 180]


def test_mismatch_answer_with_other_amount_is_a_new_command(conn) -> None:
    items = [item("chini", 1, "kg", 50), item("sarson tel", 1, "l", 180)]
    ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=250, items=items), T0)
    out = ledger.apply_parse(conn, parse(customer_name="Ramesh", credit_amount=40), T0)
    assert out.status == "saved"
    assert balance(conn, "Sharma Ji") == 450


def test_mismatch_then_high_value_confirm_does_not_loop(conn) -> None:
    items = [item("tv", 1, "pc", 11000)]
    ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=12000, items=items), T0)
    out = ledger.apply_parse(conn, parse(customer_name="Sharma ji", credit_amount=12000, items=items), T0)
    assert out.status == "needs_confirmation"
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "saved"
    assert balance(conn, "Sharma Ji") == 450 + 12000


def test_mixed_with_item_prices(conn) -> None:
    out = ledger.apply_parse(conn, parse(intent="mixed", customer_name="Suresh", cash_amount=50, items=[
        item("aata", 5, "kg", 150), item("namak", 1, "packet", 50)]), T0)
    assert out.status == "saved"
    [tx] = transactions(conn)
    assert (tx["credit_amount"], tx["cash_amount"]) == (150, 50)


def test_receipt_has_date_and_items(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Sharma ji", items=[
        item("chini", 1, "kg", 50), item("sarson tel", 1, "l", 180)]), T0)
    receipt = transactions(conn)[0]["details"]["receipt"]
    assert "28 Nov 2026" in receipt
    assert "Chini 1 kg – ₹50" in receipt
    assert "Sarson tel 1 L – ₹180" in receipt
    assert "₹230" in receipt and "₹680" in receipt


def test_old_string_items_are_normalized(conn) -> None:
    now = db.now_utc_iso(T0)
    conn.execute(
        "INSERT INTO transactions (customer_id, type, credit_amount, items, status, created_at, updated_at)"
        " VALUES (1, 'credit', 10, '[\"doodh\"]', 'saved', ?, ?)", (now, now))
    assert transactions(conn)[0]["items"] == [{"name": "doodh", "quantity": None, "unit": None, "amount": None}]


def test_item_labels() -> None:
    assert replies.item_label(item("chini", 1, "kg", 50)) == "Chini 1 kg – ₹50"
    assert replies.item_label(item("sarson tel", 0.5, "l")) == "Sarson tel 0.5 L"
    assert replies.item_label(item("doodh")) == "Doodh"


@pytest.mark.parametrize(
    "fields, added, balance_after",
    [
        ({"customer_name": "Ramesh", "credit_amount": 150}, "₹150", "₹450"),
        ({"intent": "payment", "customer_name": "Ramesh", "cash_amount": 100}, "₹100", "₹200"),
        ({"intent": "mixed", "customer_name": "Suresh", "total_amount": 200, "cash_amount": 50}, "₹150", "₹270"),
    ],
)
def test_saved_reply_never_speaks_total_balance(conn, monkeypatch, fields, added, balance_after) -> None:
    for script in ("roman", "devanagari"):
        monkeypatch.setenv("REPLY_SCRIPT", script)
        out = ledger.apply_parse(conn, parse(**fields), T0)
        assert out.status == "saved"
        assert added in out.reply
        assert "baaki" not in out.reply.lower() and "बाकी" not in out.reply
        ledger.undo_last(conn, T0)


# --- voice onboarding ---------------------------------------------------------------


def new_customer(**fields) -> ParseResult:
    return parse(intent="add_customer", **fields)


def test_voice_new_customer_reads_back_then_creates(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(customer_name="mohan", phone="98765 43210", credit_amount=500), T0)
    assert out.status == "needs_confirmation"
    assert out.suggestions == ["Haan", "Nahi"]
    assert "Mohan" in out.reply and "9 8 7 6 5 4 3 2 1 0" in out.reply and "₹500" in out.reply
    assert len(db.list_customers(conn)) == 5  # nothing created before haan

    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "created" and out.change == "credit"
    mohan = next(c for c in db.list_customers(conn) if c["name"] == "Mohan")
    assert (mohan["phone"], mohan["balance"]) == ("9876543210", 500)
    assert db.get_open_follow_up(conn) is None
    saved = [t for t in transactions(conn) if t["status"] == "saved"]
    assert saved[0]["items"][0]["name"] == "purana baaki"


def test_voice_new_customer_no_cancels(conn) -> None:
    ledger.apply_parse(conn, new_customer(customer_name="Mohan"), T0)
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="no"), T0)
    assert out.status == "cancelled"
    assert len(db.list_customers(conn)) == 5


def test_voice_new_customer_without_phone_or_dues(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(customer_name="Geeta"), T0)
    assert "bina number" in out.reply
    ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    geeta = next(c for c in db.list_customers(conn) if c["name"] == "Geeta")
    assert geeta["phone"] is None and geeta["balance"] == 0
    assert transactions(conn)[-1]["status"] == "cancelled"  # only the closed follow-up, no entry


def test_voice_new_customer_asks_name_then_merges(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(phone="9876511111"), T0)
    assert out.status == "needs_clarification"
    assert out.reply == replies.say("add_ask_name", "hinglish")
    context = ledger.build_parse_context(conn)
    assert context.open_follow_up.intent == "add_customer"
    assert context.open_follow_up.phone == "9876511111"
    # The parser merges the answer "Mohan" into the open add_customer follow-up.
    out = ledger.apply_parse(conn, new_customer(customer_name="Mohan", phone="9876511111"), T0)
    assert out.status == "needs_confirmation"


def test_voice_new_customer_bad_phone_asks_again(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(customer_name="Mohan", phone="98765"), T0)
    assert out.status == "needs_clarification"
    assert out.reply == replies.say("add_bad_phone", "hinglish")
    assert len(db.list_customers(conn)) == 5


def test_voice_new_customer_similar_name_warns(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(customer_name="Raju"), T0)
    assert out.status == "needs_confirmation"
    assert "Raju Verma" in out.reply and "Raju Kumar" in out.reply and "Phir bhi" in out.reply
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.status == "created"
    assert len(db.list_customers(conn)) == 6


def test_voice_new_customer_same_phone_warns(conn) -> None:
    out = ledger.apply_parse(conn, new_customer(customer_name="Kamla", phone="9876543210"), T0)
    assert "Ramesh Chacha" in out.reply and "number" in out.reply.lower()


def test_voice_new_customer_english(conn, monkeypatch) -> None:
    ledger.set_language(conn, "en")
    out = ledger.apply_parse(conn, new_customer(customer_name="Geeta", phone="9123400000"), T0)
    assert out.reply == "New account: Geeta, number 9 1 2 3 4 0 0 0 0 0. Is that right? Yes or no?"
    assert out.suggestions == ["Yes", "No"]
    out = ledger.apply_parse(conn, parse(intent="credit", confirmation="yes"), T0)
    assert out.reply == "Geeta's account is open."


def test_new_customer_command_replaces_open_question(conn) -> None:
    ledger.apply_parse(conn, parse(customer_name="Raju", credit_amount=80), T0)
    out = ledger.apply_parse(conn, new_customer(customer_name="Mohan"), T0)
    assert out.status == "needs_confirmation"
    assert db.get_open_follow_up(conn)["type"] == "add_customer"
