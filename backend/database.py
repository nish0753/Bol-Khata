"""SQLite storage for Bol-Khata: schema, seed data and all SQL queries.

Rules (docs/context/architecture.md):
- Money is integer rupees.
- Aliases and items are JSON-encoded lists stored as TEXT.
- Timestamps are ISO 8601 UTC strings; "today" is computed in Asia/Kolkata.
- No AI calls and no business rules here.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent / "Bol-Khata.db"


def db_path() -> Path:
    """The database file; BOLKHATA_DB_PATH overrides it (used by tests)."""
    return Path(os.getenv("BOLKHATA_DB_PATH") or DB_PATH)

# add_customer rows are only ever open follow-ups (a voice "naya khata" waiting for haan).
TRANSACTION_TYPES = ("credit", "payment", "mixed", "balance_check", "add_customer")

TRANSACTION_STATUSES = (
    "saved",  # affects balance
    "pending_amount",  # open follow-up: amount missing
    "needs_clarification",  # open follow-up: ambiguous name
    "needs_confirmation",  # open follow-up: amount above ₹10,000
    "needs_new_customer",  # open follow-up: waiting for "haan" to create customer
    "info",  # balance check shown in feed; never affects balance
    "undone",
    "deleted",
    "cancelled",
)

OPEN_FOLLOW_UP_STATUSES = (
    "pending_amount",
    "needs_clarification",
    "needs_confirmation",
    "needs_new_customer",
)


def _sql_in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS customers (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT    NOT NULL,
    aliases  TEXT    NOT NULL DEFAULT '[]',
    phone    TEXT,
    balance  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER REFERENCES customers(id),
    type            TEXT    NOT NULL CHECK (type IN ({_sql_in(TRANSACTION_TYPES)})),
    credit_amount   INTEGER NOT NULL DEFAULT 0 CHECK (credit_amount >= 0),
    cash_amount     INTEGER NOT NULL DEFAULT 0 CHECK (cash_amount >= 0),
    items           TEXT    NOT NULL DEFAULT '[]',
    raw_transcript  TEXT,
    status          TEXT    NOT NULL CHECK (status IN ({_sql_in(TRANSACTION_STATUSES)})),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    details         TEXT    NOT NULL DEFAULT '{{}}'
);

CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_transactions_customer ON transactions(customer_id);
CREATE INDEX IF NOT EXISTS idx_transactions_status ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_transactions_created ON transactions(created_at);
"""

# Fictional customers. Phone numbers are made up.
# Devanagari aliases let names match when speech-to-text returns Hindi script.
SEED_CUSTOMERS: list[dict[str, Any]] = [
    {
        "name": "Ramesh Chacha",
        "aliases": ["Ramesh", "Chacha", "Ramesh Chacha", "रमेश", "रमेश चाचा", "चाचा"],
        "phone": "9876543210",
        "balance": 300,
    },
    {
        "name": "Sharma Ji",
        "aliases": ["Sharma", "Sharma Ji", "Sharmaji", "शर्मा", "शर्मा जी"],
        "phone": "9123456780",
        "balance": 450,
    },
    {
        "name": "Suresh Yadav",
        "aliases": ["Suresh", "Yadav Ji", "Suresh Bhaiya", "सुरेश", "सुरेश यादव", "यादव जी"],
        "phone": "8789012345",
        "balance": 120,
    },
    {
        "name": "Raju Verma",
        "aliases": ["Raju", "Verma", "Verma Ji", "राजू", "राजू वर्मा", "वर्मा जी"],
        "phone": "7004123456",
        "balance": 200,
    },
    {
        "name": "Raju Kumar",
        "aliases": ["Raju", "Kumar", "Raju Kumar", "राजू", "राजू कुमार"],
        "phone": "9431567890",
        "balance": 80,
    },
]


def now_utc_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(
        timespec="seconds"
    )


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def get_connection(path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Bring a database created by an older version up to the current schema."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(transactions)")}
    if "details" not in columns:
        conn.execute("ALTER TABLE transactions ADD COLUMN details TEXT NOT NULL DEFAULT '{}'")
        conn.commit()
    (table_sql,) = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'transactions'"
    ).fetchone()
    if any(f"'{value}'" not in table_sql for value in (*TRANSACTION_TYPES, *TRANSACTION_STATUSES)):
        _rebuild_transactions(conn)


def _rebuild_transactions(conn: sqlite3.Connection) -> None:
    """SQLite cannot alter a CHECK constraint, so copy rows into a fresh table."""
    columns = (
        "id, customer_id, type, credit_amount, cash_amount, items, raw_transcript,"
        " status, created_at, updated_at, details"
    )
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        with conn:
            conn.execute("ALTER TABLE transactions RENAME TO transactions_old")
            for index in ("idx_transactions_customer", "idx_transactions_status", "idx_transactions_created"):
                conn.execute(f"DROP INDEX IF EXISTS {index}")
        conn.executescript(SCHEMA)
        with conn:
            conn.execute(f"INSERT INTO transactions ({columns}) SELECT {columns} FROM transactions_old")
            conn.execute("DROP TABLE transactions_old")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def seed_customers(conn: sqlite3.Connection) -> int:
    """Insert the sample customers only if the table is empty. Returns rows added."""
    (count,) = conn.execute("SELECT COUNT(*) FROM customers").fetchone()
    if count:
        return 0
    with conn:
        conn.executemany(
            "INSERT INTO customers (name, aliases, phone, balance) VALUES (?, ?, ?, ?)",
            [
                (c["name"], json.dumps(c["aliases"], ensure_ascii=False), c["phone"], c["balance"])
                for c in SEED_CUSTOMERS
            ],
        )
    return len(SEED_CUSTOMERS)


def init_db(path: Path | str | None = None) -> None:
    """Create the schema and seed data. Safe to call on every startup."""
    conn = get_connection(path)
    try:
        create_schema(conn)
        seed_customers(conn)
    finally:
        conn.close()


def _customer_from_row(row: sqlite3.Row) -> dict[str, Any]:
    customer = dict(row)
    customer["aliases"] = json.loads(customer["aliases"])
    return customer


def list_customers(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """All customers, highest pending balance first."""
    rows = conn.execute(
        "SELECT id, name, aliases, phone, balance FROM customers ORDER BY balance DESC, name"
    ).fetchall()
    return [_customer_from_row(row) for row in rows]


def get_customer(conn: sqlite3.Connection, customer_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT id, name, aliases, phone, balance FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    return _customer_from_row(row) if row else None


def create_customer(
    conn: sqlite3.Connection, name: str, aliases: list[str], phone: str | None = None
) -> int:
    cursor = conn.execute(
        "INSERT INTO customers (name, aliases, phone, balance) VALUES (?, ?, ?, 0)",
        (name, json.dumps(aliases, ensure_ascii=False), phone),
    )
    return int(cursor.lastrowid)


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def update_customer(
    conn: sqlite3.Connection, customer_id: int, *, name: str, phone: str | None, aliases: list[str]
) -> None:
    conn.execute(
        "UPDATE customers SET name = ?, phone = ?, aliases = ? WHERE id = ?",
        (name, phone, json.dumps(aliases, ensure_ascii=False), customer_id),
    )


def adjust_balance(conn: sqlite3.Connection, customer_id: int, delta: int) -> int:
    """Add delta to the customer's balance and return the new balance."""
    conn.execute("UPDATE customers SET balance = balance + ? WHERE id = ?", (delta, customer_id))
    (balance,) = conn.execute(
        "SELECT balance FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    return int(balance)


# --- transactions ------------------------------------------------------------

_TRANSACTION_COLUMNS = (
    "id, customer_id, type, credit_amount, cash_amount, items, raw_transcript,"
    " status, created_at, updated_at, details"
)


def _normalize_items(items: list[Any]) -> list[dict[str, Any]]:
    """Items are {name, quantity, unit, amount}; older rows stored plain names."""
    keys = ("name", "quantity", "unit", "amount")
    normalized = []
    for item in items:
        if isinstance(item, str):
            item = {"name": item}
        normalized.append({key: item.get(key) for key in keys})
    return normalized


def _transaction_from_row(row: sqlite3.Row) -> dict[str, Any]:
    transaction = dict(row)
    transaction["items"] = _normalize_items(json.loads(transaction["items"]))
    transaction["details"] = json.loads(transaction["details"])
    return transaction


def insert_transaction(
    conn: sqlite3.Connection,
    *,
    customer_id: int | None,
    type: str,
    status: str,
    now: str,
    credit_amount: int = 0,
    cash_amount: int = 0,
    items: list[dict[str, Any]] | None = None,
    raw_transcript: str | None = None,
    details: dict[str, Any] | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO transactions (customer_id, type, credit_amount, cash_amount, items,"
        " raw_transcript, status, created_at, updated_at, details)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            customer_id,
            type,
            credit_amount,
            cash_amount,
            json.dumps(items or [], ensure_ascii=False),
            raw_transcript,
            status,
            now,
            now,
            json.dumps(details or {}, ensure_ascii=False),
        ),
    )
    return int(cursor.lastrowid)


def update_transaction(conn: sqlite3.Connection, transaction_id: int, now: str, **fields: Any) -> None:
    """Update the given columns (status, customer_id, amounts, details) and updated_at."""
    allowed = {"status", "customer_id", "credit_amount", "cash_amount", "details"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"Cannot update columns: {sorted(unknown)}")
    if "details" in fields:
        fields["details"] = json.dumps(fields["details"], ensure_ascii=False)
    assignments = ", ".join(f"{column} = ?" for column in fields)
    conn.execute(
        f"UPDATE transactions SET {assignments}, updated_at = ? WHERE id = ?",
        (*fields.values(), now, transaction_id),
    )


def get_transaction(conn: sqlite3.Connection, transaction_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT {_TRANSACTION_COLUMNS} FROM transactions WHERE id = ?", (transaction_id,)
    ).fetchone()
    return _transaction_from_row(row) if row else None


def get_open_follow_up(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The most recent open follow-up (there should be at most one)."""
    row = conn.execute(
        f"SELECT {_TRANSACTION_COLUMNS} FROM transactions"
        f" WHERE status IN ({_sql_in(OPEN_FOLLOW_UP_STATUSES)})"
        " ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return _transaction_from_row(row) if row else None


def get_last_saved_entry(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The most recently saved ledger entry (credit, payment or mixed)."""
    row = conn.execute(
        f"SELECT {_TRANSACTION_COLUMNS} FROM transactions"
        " WHERE status = 'saved' AND type IN ('credit', 'payment', 'mixed')"
        " ORDER BY updated_at DESC, id DESC LIMIT 1"
    ).fetchone()
    return _transaction_from_row(row) if row else None


# --- dashboard queries -------------------------------------------------------

FEED_STATUSES = ("saved", "info", "undone")


def today_totals(conn: sqlite3.Connection, since_utc: str) -> tuple[int, int]:
    """(credit, cash) of entries saved at or after since_utc."""
    row = conn.execute(
        "SELECT COALESCE(SUM(credit_amount), 0), COALESCE(SUM(cash_amount), 0)"
        " FROM transactions WHERE status = 'saved' AND created_at >= ?",
        (since_utc,),
    ).fetchone()
    return int(row[0]), int(row[1])


def total_pending(conn: sqlite3.Connection) -> int:
    """Sum of what customers owe (advances, i.e. negative balances, are not pending)."""
    (total,) = conn.execute(
        "SELECT COALESCE(SUM(balance), 0) FROM customers WHERE balance > 0"
    ).fetchone()
    return int(total)


def last_activity_by_customer(conn: sqlite3.Connection) -> dict[int, str]:
    rows = conn.execute(
        "SELECT customer_id, MAX(updated_at) FROM transactions"
        " WHERE customer_id IS NOT NULL AND status IN ('saved', 'info', 'undone')"
        " GROUP BY customer_id"
    ).fetchall()
    return {int(row[0]): row[1] for row in rows}


def recent_feed(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    """Recent feed items (saved, balance checks, undone), newest first, with customer info."""
    rows = conn.execute(
        f"SELECT t.id, t.customer_id, t.type, t.credit_amount, t.cash_amount, t.items,"
        f" t.raw_transcript, t.status, t.created_at, t.updated_at, t.details,"
        f" c.name AS customer_name, c.phone AS customer_phone"
        f" FROM transactions t LEFT JOIN customers c ON c.id = t.customer_id"
        f" WHERE t.status IN ({_sql_in(FEED_STATUSES)})"
        f" ORDER BY t.created_at DESC, t.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [_transaction_from_row(row) for row in rows]


def customer_history(conn: sqlite3.Connection, customer_id: int) -> list[dict[str, Any]]:
    """A customer's saved ledger entries, newest first."""
    rows = conn.execute(
        f"SELECT {_TRANSACTION_COLUMNS} FROM transactions"
        " WHERE customer_id = ? AND status = 'saved' AND type IN ('credit', 'payment', 'mixed')"
        " ORDER BY created_at DESC, id DESC",
        (customer_id,),
    ).fetchall()
    return [_transaction_from_row(row) for row in rows]
