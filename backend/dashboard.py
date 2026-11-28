"""Dashboard data: everything the frontend renders, in one response.

Read-only. Queries come from database.py and wording from replies.py.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

import database as db
import parser as voice_parser
import replies
from ledger import UNDO_WINDOW, current_language

IST = replies.IST


def start_of_today_utc(now: datetime) -> str:
    local_midnight = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    return db.now_utc_iso(local_midnight)


def build_dashboard(conn: sqlite3.Connection, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    script = current_language(conn)

    credit_today, cash_today = db.today_totals(conn, start_of_today_utc(now))
    last_activity = db.last_activity_by_customer(conn)

    customers = []
    for c in db.list_customers(conn):
        reminder = replies.say("reminder", script, name=c["name"], balance=c["balance"])
        customers.append(
            {
                "id": c["id"],
                "name": c["name"],
                "phone": c["phone"],
                "balance": c["balance"],
                "last_activity": last_activity.get(c["id"]),
                "reminder_text": reminder,
                "reminder_url": replies.whatsapp_url(c["phone"], reminder) if c["balance"] > 0 else None,
            }
        )

    last_saved = db.get_last_saved_entry(conn)
    undoable_id = None
    undo_expires_at = None
    if last_saved:
        expires = db.parse_iso(last_saved["updated_at"]) + UNDO_WINDOW
        if now <= expires:
            undoable_id = last_saved["id"]
            undo_expires_at = db.now_utc_iso(expires)

    feed = []
    for t in db.recent_feed(conn):
        receipt = t["details"].get("receipt") if t["status"] == "saved" else None
        feed.append(
            {
                "id": t["id"],
                "customer_id": t["customer_id"],
                "customer_name": t["customer_name"],
                "type": t["type"],
                "status": t["status"],
                "credit_amount": t["credit_amount"],
                "cash_amount": t["cash_amount"],
                "items": t["items"],
                "transcript": t["raw_transcript"],
                "created_at": t["created_at"],
                "updated_at": t["updated_at"],
                "balance_after": t["details"].get("balance_after", t["details"].get("balance")),
                "receipt": receipt,
                "receipt_url": replies.whatsapp_url(t["customer_phone"], receipt) if receipt else None,
                "editable": t["status"] == "saved" and t["type"] != "balance_check",
                "can_undo": t["id"] == undoable_id,
                "undo_expires_at": undo_expires_at if t["id"] == undoable_id else None,
            }
        )

    latest = next((item for item in feed if item["receipt"]), None)
    latest_confirmation = (
        {
            "transaction_id": latest["id"],
            "customer_name": latest["customer_name"],
            "text": latest["receipt"],
            "whatsapp_url": latest["receipt_url"],
        }
        if latest
        else None
    )

    open_row = db.get_open_follow_up(conn)
    open_follow_up = (
        {
            "transaction_id": open_row["id"],
            "status": open_row["status"],
            "question": open_row["details"].get("question"),
            "suggestions": open_row["details"].get("suggestions", []),
        }
        if open_row
        else None
    )

    return {
        "server_time": db.now_utc_iso(now),
        "today": {"credit": credit_today, "cash": cash_today},
        "total_pending": db.total_pending(conn),
        "customers": customers,
        "recent_transactions": feed,
        "latest_confirmation": latest_confirmation,
        "open_follow_up": open_follow_up,
        # Spoken by the browser when it rejects a silent recording without calling the server.
        "unclear_reply": replies.unclear(script),
        "language": {"code": script, "options": replies.language_options()},
        # False when no AI key is set: the app still runs, voice shows "key not set".
        "voice_ready": voice_parser.voice_key_set(),
    }


def build_customer_profile(conn: sqlite3.Connection, customer_id: int) -> dict[str, Any] | None:
    """One customer's khata: summary plus saved entries grouped by India date, newest first."""
    customer = db.get_customer(conn, customer_id)
    if customer is None:
        return None
    script = current_language(conn)
    reminder = replies.say("reminder", script, name=customer["name"], balance=customer["balance"])
    history = db.customer_history(conn, customer_id)

    days: list[dict[str, Any]] = []
    for t in history:
        created = db.parse_iso(t["created_at"])
        local = created.astimezone(IST)
        day_key = local.date().isoformat()
        if not days or days[-1]["date"] != day_key:
            days.append({"date": day_key, "label": replies.date_label(created), "credit": 0, "cash": 0, "entries": []})
        day = days[-1]
        day["credit"] += t["credit_amount"]
        day["cash"] += t["cash_amount"]
        receipt = t["details"].get("receipt")
        day["entries"].append(
            {
                "id": t["id"],
                "type": t["type"],
                "time": local.strftime("%I:%M %p").lstrip("0"),
                "created_at": t["created_at"],
                "items": t["items"],
                "credit_amount": t["credit_amount"],
                "cash_amount": t["cash_amount"],
                "balance_after": t["details"].get("balance_after"),
                "transcript": t["raw_transcript"],
                "receipt": receipt,
                "receipt_url": replies.whatsapp_url(customer["phone"], receipt) if receipt else None,
                "edited": bool(t["details"].get("edited")),
            }
        )

    return {
        "customer": {
            "id": customer["id"],
            "name": customer["name"],
            "phone": customer["phone"],
            "aliases": customer["aliases"],
            "balance": customer["balance"],
            "reminder_text": reminder,
            "reminder_url": replies.whatsapp_url(customer["phone"], reminder) if customer["balance"] > 0 else None,
        },
        "stats": {
            "total_credit": sum(t["credit_amount"] for t in history),
            "total_paid": sum(t["cash_amount"] for t in history),
            "entries": len(history),
            "first_entry_at": history[-1]["created_at"] if history else None,
            "last_entry_at": history[0]["created_at"] if history else None,
        },
        "days": days,
    }
