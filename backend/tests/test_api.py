"""Endpoint tests: offline, temp database, fake parser."""

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import database as db
import main
from parser import ParseResult, ParserKeyMissing, ParserUnavailable


class FakeParser:
    """Returns queued ParseResults and records what it was called with."""

    def __init__(self) -> None:
        self.queue: list[ParseResult | Exception] = []
        self.calls: list[dict] = []

    def push(self, **fields) -> None:
        data = {"intent": "credit", "confidence": 0.95, "reply": "ok"} | fields
        self.queue.append(ParseResult(**data))

    def __call__(self, **kwargs) -> ParseResult:
        self.calls.append(kwargs)
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def fake_parser() -> FakeParser:
    return FakeParser()


@pytest.fixture
def client(tmp_path: Path, monkeypatch, fake_parser):
    monkeypatch.setenv("BOLKHATA_DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("REPLY_SCRIPT", "roman")
    main.app.dependency_overrides[main.get_parser] = lambda: fake_parser
    with TestClient(main.app) as test_client:  # runs lifespan -> init_db on temp file
        yield test_client
    main.app.dependency_overrides.clear()


def customer(body: dict, name: str) -> dict:
    return next(c for c in body["customers"] if c["name"] == name)


def say(client, text: str) -> dict:
    response = client.post("/api/voice-command", data={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


# --- dashboard ---------------------------------------------------------------


def test_dashboard_initial_state(client) -> None:
    body = client.get("/api/dashboard").json()
    assert body["today"] == {"credit": 0, "cash": 0}
    assert body["total_pending"] == 300 + 450 + 120 + 200 + 80
    assert [c["balance"] for c in body["customers"]] == [450, 300, 200, 120, 80]
    assert body["recent_transactions"] == []
    assert body["latest_confirmation"] is None
    assert body["open_follow_up"] is None
    assert body["unclear_reply"].startswith("Awaaz saaf nahi")
    sharma = customer(body, "Sharma Ji")
    assert sharma["reminder_url"].startswith("https://wa.me/919123456780?text=")
    assert "₹450" in sharma["reminder_text"]


# --- voice command -------------------------------------------------------------


def test_text_command_saves_and_returns_dashboard(client, fake_parser) -> None:
    fake_parser.push(customer_name="Ramesh chacha", credit_amount=150, items=["cheeni", "tel"],
                     transcript="Ramesh chacha ko 150 ka cheeni aur tel udhaar likh do")
    body = say(client, "Ramesh chacha ko 150 ka cheeni aur tel udhaar likh do")
    assert body["status"] == "saved"
    assert body["change"] == "credit"
    assert "₹150" in body["reply"] and "₹450" not in body["reply"]
    dash = body["dashboard"]
    assert customer(dash, "Ramesh Chacha")["balance"] == 450
    assert customer(dash, "Ramesh Chacha")["last_activity"] is not None
    assert dash["today"] == {"credit": 150, "cash": 0}
    [item] = dash["recent_transactions"]
    assert item["can_undo"] and item["editable"]
    assert item["transcript"].startswith("Ramesh chacha")
    assert item["receipt_url"].startswith("https://wa.me/919876543210")
    assert dash["latest_confirmation"]["transaction_id"] == item["id"]


def test_parser_receives_context(client, fake_parser) -> None:
    fake_parser.push(customer_name="Raju", credit_amount=80)
    say(client, "Raju ko 80")
    context = fake_parser.calls[0]["context"]
    assert {c.name for c in context.customers} >= {"Raju Verma", "Raju Kumar"}
    assert fake_parser.calls[0]["text"] == "Raju ko 80"


def test_clarify_flow_persists_in_dashboard(client, fake_parser) -> None:
    fake_parser.push(customer_name="Raju", credit_amount=80, items=["doodh"])
    body = say(client, "Raju ko 80 ka doodh udhaar likh do")
    assert body["status"] == "needs_clarification"
    assert set(body["suggestions"]) == {"Raju Verma", "Raju Kumar"}

    # A reload (fresh GET) still shows the open question and chips.
    dash = client.get("/api/dashboard").json()
    assert dash["open_follow_up"]["status"] == "needs_clarification"
    assert set(dash["open_follow_up"]["suggestions"]) == {"Raju Verma", "Raju Kumar"}
    assert dash["recent_transactions"] == []

    fake_parser.push(customer_name="Raju Verma", credit_amount=80, items=["doodh"])
    body = say(client, "Raju Verma")
    assert body["status"] == "saved"
    assert customer(body["dashboard"], "Raju Verma")["balance"] == 280
    assert body["dashboard"]["open_follow_up"] is None


def test_audio_upload_is_passed_to_parser(client, fake_parser) -> None:
    fake_parser.push(intent="balance_check", customer_name="Sharma ji", transcript="Sharma ji ka kitna baaki hai")
    response = client.post(
        "/api/voice-command", files={"audio": ("clip.webm", b"\x1a\x45\xdf\xa3", "audio/webm")}
    )
    assert response.status_code == 200
    assert fake_parser.calls[0]["audio"] == b"\x1a\x45\xdf\xa3"
    assert fake_parser.calls[0]["mime_type"] == "audio/webm"
    body = response.json()
    assert body["status"] == "info"
    assert body["transcript"] == "Sharma ji ka kitna baaki hai"
    [item] = body["dashboard"]["recent_transactions"]
    assert item["type"] == "balance_check" and not item["editable"] and item["receipt"] is None


def test_needs_exactly_one_input(client) -> None:
    assert client.post("/api/voice-command").status_code == 422
    response = client.post(
        "/api/voice-command",
        data={"text": "x"},
        files={"audio": ("a.webm", b"x", "audio/webm")},
    )
    assert response.status_code == 422


def test_empty_audio_rejected(client) -> None:
    response = client.post("/api/voice-command", files={"audio": ("a.webm", b"", "audio/webm")})
    assert response.status_code == 422


def test_parser_unavailable_returns_503_with_reply(client, fake_parser) -> None:
    fake_parser.queue.append(ParserUnavailable("no key"))
    response = client.post("/api/voice-command", data={"text": "Ramesh ko 150"})
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["reply"]
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 300


def test_missing_key_says_key_not_set(client, monkeypatch) -> None:
    """No GEMINI_API_KEY: the app still runs, the dashboard flags it, and voice says so."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    main.app.dependency_overrides.pop(main.get_parser)  # use the real parser, which needs the key
    assert client.get("/api/dashboard").json()["voice_ready"] is False
    response = client.post("/api/voice-command", data={"text": "Ramesh ko 150"})
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["reply"]


def test_key_missing_is_a_parser_unavailable() -> None:
    assert issubclass(ParserKeyMissing, ParserUnavailable)


def test_low_confidence_saves_nothing(client, fake_parser) -> None:
    fake_parser.push(intent="clarify", confidence=0.3)
    body = say(client, "hmm")
    assert body["status"] == "unclear"
    assert body["dashboard"]["recent_transactions"] == []


# --- undo ----------------------------------------------------------------------


def test_undo_endpoint(client, fake_parser) -> None:
    fake_parser.push(intent="payment", customer_name="Ramesh chacha", cash_amount=100)
    say(client, "Ramesh chacha ne 100 jama kar diye")
    body = client.post("/api/undo-last").json()
    assert body["status"] == "undone"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 300
    [item] = body["dashboard"]["recent_transactions"]
    assert item["status"] == "undone" and not item["can_undo"] and not item["editable"]
    assert body["dashboard"]["today"] == {"credit": 0, "cash": 0}


def test_undo_window_expired(client, fake_parser) -> None:
    fake_parser.push(customer_name="Ramesh", credit_amount=150)
    tx_id = say(client, "Ramesh ko 150")["transaction_id"]
    conn = db.get_connection()
    old = db.now_utc_iso(db.parse_iso(db.get_transaction(conn, tx_id)["updated_at"]) - timedelta(seconds=40))
    conn.execute("UPDATE transactions SET updated_at = ? WHERE id = ?", (old, tx_id))
    conn.commit()
    conn.close()
    assert client.get("/api/dashboard").json()["recent_transactions"][0]["can_undo"] is False
    body = client.post("/api/undo-last").json()
    assert body["status"] == "nothing_to_undo"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 450


# --- patch ---------------------------------------------------------------------


def test_patch_edit_amount(client, fake_parser) -> None:
    fake_parser.push(customer_name="Ramesh", credit_amount=150)
    tx_id = say(client, "Ramesh ko 150")["transaction_id"]
    body = client.patch(f"/api/transactions/{tx_id}", json={"credit_amount": 120}).json()
    assert body["status"] == "edited"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 420
    item = body["dashboard"]["recent_transactions"][0]
    assert item["credit_amount"] == 120 and "₹120" in item["receipt"]
    assert body["dashboard"]["today"]["credit"] == 120


def test_patch_edit_mixed(client, fake_parser) -> None:
    fake_parser.push(intent="mixed", customer_name="Suresh", total_amount=200, cash_amount=50)
    tx_id = say(client, "Suresh 200, 50 cash")["transaction_id"]
    body = client.patch(f"/api/transactions/{tx_id}", json={"credit_amount": 100, "cash_amount": 100}).json()
    assert customer(body["dashboard"], "Suresh Yadav")["balance"] == 120 + 100


def test_patch_edit_payment(client, fake_parser) -> None:
    fake_parser.push(intent="payment", customer_name="Ramesh", cash_amount=100)
    tx_id = say(client, "Ramesh 100 jama")["transaction_id"]
    body = client.patch(f"/api/transactions/{tx_id}", json={"cash_amount": 50}).json()
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 250


def test_patch_delete(client, fake_parser) -> None:
    fake_parser.push(customer_name="Ramesh", credit_amount=150)
    tx_id = say(client, "Ramesh ko 150")["transaction_id"]
    body = client.patch(f"/api/transactions/{tx_id}", json={"delete": True}).json()
    assert body["status"] == "deleted"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 300
    assert body["dashboard"]["recent_transactions"] == []


def test_patch_rejects_non_saved_entries(client, fake_parser) -> None:
    fake_parser.push(intent="balance_check", customer_name="Sharma ji")
    tx_id = say(client, "Sharma ji ka kitna baaki")["transaction_id"]
    response = client.patch(f"/api/transactions/{tx_id}", json={"delete": True})
    assert response.status_code == 409
    assert response.json()["status"] == "not_editable"


def test_patch_validation(client, fake_parser) -> None:
    assert client.patch("/api/transactions/999", json={"delete": True}).status_code == 404
    fake_parser.push(customer_name="Ramesh", credit_amount=150)
    tx_id = say(client, "Ramesh ko 150")["transaction_id"]
    assert client.patch(f"/api/transactions/{tx_id}", json={}).status_code == 422
    assert client.patch(f"/api/transactions/{tx_id}", json={"credit_amount": -5}).status_code == 422
    assert client.patch(f"/api/transactions/{tx_id}", json={"credit_amount": 0}).status_code == 409


def test_cancelled_follow_ups_never_show_in_feed(client, fake_parser) -> None:
    fake_parser.push(customer_name="Mohan", credit_amount=60)
    say(client, "Mohan ko 60")
    fake_parser.push(intent="credit", confirmation="no")
    body = say(client, "nahi")
    assert body["status"] == "cancelled"
    assert body["dashboard"]["recent_transactions"] == []
    assert len(body["dashboard"]["customers"]) == 5


# --- customer profile ------------------------------------------------------------


def test_customer_profile_date_wise(client, fake_parser) -> None:
    fake_parser.push(customer_name="Sharma ji", items=[
        {"name": "chini", "quantity": 1, "unit": "kg", "amount": 50},
        {"name": "sarson tel", "quantity": 1, "unit": "l", "amount": 180}])
    say(client, "Sharma ji ko 1 kilo chini 50 ka aur 1 litre sarson tel 180 ka")
    fake_parser.push(intent="payment", customer_name="Sharma ji", cash_amount=100)
    say(client, "Sharma ji ne 100 jama kiye")
    fake_parser.push(customer_name="Ramesh", credit_amount=40)
    say(client, "Ramesh ko 40")

    sharma_id = customer(client.get("/api/dashboard").json(), "Sharma Ji")["id"]
    body = client.get(f"/api/customers/{sharma_id}").json()
    assert body["customer"]["name"] == "Sharma Ji"
    assert body["customer"]["balance"] == 450 + 230 - 100
    assert body["stats"] == body["stats"] | {"total_credit": 230, "total_paid": 100, "entries": 2}
    [day] = body["days"]
    assert day["credit"] == 230 and day["cash"] == 100
    assert [e["type"] for e in day["entries"]] == ["payment", "credit"]  # newest first
    credit_entry = day["entries"][1]
    assert credit_entry["items"][1] == {"name": "sarson tel", "quantity": 1.0, "unit": "l", "amount": 180}
    assert credit_entry["balance_after"] == 680
    assert credit_entry["receipt_url"].startswith("https://wa.me/91")


def test_customer_profile_excludes_undone_and_404(client, fake_parser) -> None:
    fake_parser.push(customer_name="Ramesh", credit_amount=40)
    say(client, "Ramesh ko 40")
    client.post("/api/undo-last")
    ramesh_id = customer(client.get("/api/dashboard").json(), "Ramesh Chacha")["id"]
    assert client.get(f"/api/customers/{ramesh_id}").json()["days"] == []
    assert client.get("/api/customers/999").status_code == 404


# --- manual entry ------------------------------------------------------------------


def test_manual_credit_and_payment(client) -> None:
    ramesh = customer(client.get("/api/dashboard").json(), "Ramesh Chacha")["id"]
    body = client.post("/api/transactions", json={"customer_id": ramesh, "type": "credit", "credit_amount": 100,
                                                  "items": [{"name": "chini", "quantity": 1, "unit": "kg"}]}).json()
    assert body["status"] == "saved" and body["change"] == "credit"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 400
    item = body["dashboard"]["recent_transactions"][0]
    assert item["transcript"] is None and item["editable"] and "₹100" in item["receipt"]

    body = client.post("/api/transactions", json={"customer_id": ramesh, "type": "payment", "cash_amount": 250}).json()
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 150
    profile = client.get(f"/api/customers/{ramesh}").json()
    assert profile["stats"]["entries"] == 2


def test_manual_mixed(client) -> None:
    suresh = customer(client.get("/api/dashboard").json(), "Suresh Yadav")["id"]
    body = client.post("/api/transactions", json={"customer_id": suresh, "type": "mixed",
                                                  "credit_amount": 150, "cash_amount": 50}).json()
    assert customer(body["dashboard"], "Suresh Yadav")["balance"] == 270


def test_manual_high_value_needs_confirmed_flag(client) -> None:
    sharma = customer(client.get("/api/dashboard").json(), "Sharma Ji")["id"]
    response = client.post("/api/transactions", json={"customer_id": sharma, "type": "credit", "credit_amount": 12000})
    assert response.status_code == 409 and response.json()["status"] == "needs_confirmation"
    assert customer(response.json()["dashboard"], "Sharma Ji")["balance"] == 450
    body = client.post("/api/transactions", json={"customer_id": sharma, "type": "credit",
                                                  "credit_amount": 12000, "confirmed": True}).json()
    assert body["status"] == "saved"
    assert customer(body["dashboard"], "Sharma Ji")["balance"] == 12450


@pytest.mark.parametrize("payload", [
    {"type": "credit", "credit_amount": 0},
    {"type": "payment", "cash_amount": 0},
    {"type": "mixed", "credit_amount": 100, "cash_amount": 0},
])
def test_manual_rejects_empty_amounts(client, payload) -> None:
    ramesh = customer(client.get("/api/dashboard").json(), "Ramesh Chacha")["id"]
    response = client.post("/api/transactions", json={"customer_id": ramesh} | payload)
    assert response.status_code == 409
    assert customer(response.json()["dashboard"], "Ramesh Chacha")["balance"] == 300


def test_manual_validation(client) -> None:
    assert client.post("/api/transactions", json={"customer_id": 999, "type": "credit", "credit_amount": 5}).status_code == 404
    assert client.post("/api/transactions", json={"customer_id": 1, "type": "refund", "credit_amount": 5}).status_code == 422
    assert client.post("/api/transactions", json={"customer_id": 1, "type": "credit", "credit_amount": -5}).status_code == 422


def test_manual_entry_can_be_edited_undone_and_deleted(client) -> None:
    ramesh = customer(client.get("/api/dashboard").json(), "Ramesh Chacha")["id"]
    tx = client.post("/api/transactions", json={"customer_id": ramesh, "type": "credit", "credit_amount": 100}).json()["transaction_id"]
    body = client.patch(f"/api/transactions/{tx}", json={"credit_amount": 80}).json()
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 380
    body = client.post("/api/undo-last").json()
    assert body["status"] == "undone"
    assert customer(body["dashboard"], "Ramesh Chacha")["balance"] == 300


# --- language ----------------------------------------------------------------------


def test_language_default_and_switch(client, fake_parser) -> None:
    body = client.get("/api/settings").json()
    assert body["language"] == "hinglish"
    assert [o["code"] for o in body["languages"]] == ["hi", "hinglish", "en"]
    assert client.get("/api/dashboard").json()["language"]["code"] == "hinglish"

    body = client.put("/api/settings", json={"language": "en"}).json()
    assert body["reply"] == "Language set to English."
    assert body["dashboard"]["language"]["code"] == "en"
    assert body["dashboard"]["unclear_reply"].startswith("Sorry")

    fake_parser.push(customer_name="Ramesh", credit_amount=150)
    body = say(client, "Add 150 to Ramesh chacha")
    assert body["reply"] == "₹150 added as credit to Ramesh Chacha's account."
    assert fake_parser.calls[-1]["language"] == "en"
    assert "Total due: ₹450" in body["dashboard"]["recent_transactions"][0]["receipt"]
    assert "Hello Ramesh Chacha" in customer(body["dashboard"], "Ramesh Chacha")["reminder_text"]

    fake_parser.push(customer_name="Mohan", credit_amount=60)
    assert say(client, "Mohan 60")["suggestions"] == ["Yes", "No"]

    body = client.put("/api/settings", json={"language": "hi"}).json()
    assert body["reply"] == "भाषा हिन्दी कर दी गई।"
    assert client.put("/api/settings", json={"language": "kn"}).status_code == 422


def test_language_survives_restart(tmp_path, monkeypatch, fake_parser) -> None:
    monkeypatch.setenv("BOLKHATA_DB_PATH", str(tmp_path / "lang.db"))
    with TestClient(main.app) as c:
        c.put("/api/settings", json={"language": "en"})
    with TestClient(main.app) as c:
        assert c.get("/api/settings").json()["language"] == "en"


# --- customers: add / edit -------------------------------------------------------------


def test_add_customer_with_phone_aliases_and_opening_balance(client) -> None:
    body = client.post("/api/customers", json={
        "name": "mohan lal", "phone": "+91 98765-11111", "aliases": ["Mohan bhaiya", "मोहन", "mohan lal"],
        "opening_balance": 500}).json()
    assert body["status"] == "created"
    mohan = customer(body["dashboard"], "Mohan Lal")
    assert mohan["phone"] == "9876511111" and mohan["balance"] == 500
    assert body["change"] == "credit" and body["changed_customer_id"] == mohan["id"]
    profile = client.get(f"/api/customers/{mohan['id']}").json()
    assert profile["customer"]["aliases"] == ["Mohan Lal", "Mohan bhaiya", "मोहन"]
    [day] = profile["days"]
    assert day["entries"][0]["items"][0]["name"] == "purana baaki"
    assert day["entries"][0]["balance_after"] == 500


def test_new_customer_is_matched_by_voice_alias(client, fake_parser) -> None:
    client.post("/api/customers", json={"name": "Mohan Lal", "aliases": ["Mohan bhaiya"]})
    fake_parser.push(customer_name="Mohan bhaiya", credit_amount=40)
    body = say(client, "Mohan bhaiya ko 40")
    assert body["status"] == "saved"
    assert customer(body["dashboard"], "Mohan Lal")["balance"] == 40


def test_add_customer_without_phone_or_balance(client) -> None:
    body = client.post("/api/customers", json={"name": "Geeta"}).json()
    geeta = customer(body["dashboard"], "Geeta")
    assert geeta["phone"] is None and geeta["balance"] == 0 and geeta["reminder_url"] is None


def test_similar_name_warns_then_force_creates(client) -> None:
    response = client.post("/api/customers", json={"name": "Raju"})
    assert response.status_code == 409
    body = response.json()
    assert body["status"] == "similar" and set(body["similar"]) == {"Raju Verma", "Raju Kumar"}
    assert len(body["dashboard"]["customers"]) == 5
    body = client.post("/api/customers", json={"name": "Raju", "force": True}).json()
    assert body["status"] == "created" and len(body["dashboard"]["customers"]) == 6


def test_same_phone_warns(client) -> None:
    response = client.post("/api/customers", json={"name": "Kamla", "phone": "9876543210"})
    assert response.status_code == 409 and response.json()["similar"] == ["Ramesh Chacha"]


def test_large_opening_balance_needs_confirmation(client) -> None:
    response = client.post("/api/customers", json={"name": "Geeta", "opening_balance": 15000})
    assert response.status_code == 409 and response.json()["status"] == "needs_confirmation"
    body = client.post("/api/customers", json={"name": "Geeta", "opening_balance": 15000, "confirmed": True}).json()
    assert customer(body["dashboard"], "Geeta")["balance"] == 15000


@pytest.mark.parametrize("payload", [{"name": "  "}, {"name": "X", "phone": "12345"}, {"name": "X", "phone": "5876543210"},
                                     {"name": "X", "opening_balance": -1}])
def test_add_customer_validation(client, payload) -> None:
    assert client.post("/api/customers", json=payload).status_code == 422


def test_edit_customer_details_keeps_balance(client) -> None:
    sharma = customer(client.get("/api/dashboard").json(), "Sharma Ji")
    body = client.patch(f"/api/customers/{sharma['id']}", json={
        "phone": "9000000001", "aliases": ["Sharma", "Pandit ji"]}).json()
    assert body["status"] == "updated"
    updated = customer(body["dashboard"], "Sharma Ji")
    assert updated["phone"] == "9000000001" and updated["balance"] == 450
    profile = client.get(f"/api/customers/{sharma['id']}").json()
    assert "Pandit ji" in profile["customer"]["aliases"]


def test_edit_customer_rename_and_clear_phone(client) -> None:
    suresh = customer(client.get("/api/dashboard").json(), "Suresh Yadav")
    body = client.patch(f"/api/customers/{suresh['id']}", json={"name": "Suresh Yadav Ji", "phone": None}).json()
    assert body["status"] == "updated"
    renamed = customer(body["dashboard"], "Suresh Yadav Ji")
    assert renamed["phone"] is None and renamed["balance"] == 120


def test_edit_customer_rename_to_existing_warns(client) -> None:
    suresh = customer(client.get("/api/dashboard").json(), "Suresh Yadav")
    response = client.patch(f"/api/customers/{suresh['id']}", json={"name": "Ramesh Chacha"})
    assert response.status_code == 409 and response.json()["similar"] == ["Ramesh Chacha"]


def test_edit_unknown_customer_404(client) -> None:
    assert client.patch("/api/customers/999", json={"phone": "9000000001"}).status_code == 404
    assert client.patch("/api/customers/1", json={"phone": "123"}).status_code == 422


# --- serving the built frontend ------------------------------------------------------


def test_serves_frontend_build_with_spa_fallback(client, tmp_path, monkeypatch) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("nope")
    monkeypatch.setattr(main, "FRONTEND_DIST", dist)

    assert client.get("/").text == "<html>app</html>"
    asset = client.get("/assets/app.js")
    assert asset.text == "console.log(1)" and "immutable" in asset.headers["cache-control"]
    assert client.get("/khata/5").text == "<html>app</html>"  # SPA route
    assert client.get("/../secret.txt").text != "nope"
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.get("/api/health").json() == {"status": "ok"}


def test_no_frontend_build_gives_404(client, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "missing")
    assert client.get("/").status_code == 404
