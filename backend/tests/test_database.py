import re
import sqlite3
from pathlib import Path

import pytest

import database


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    database.init_db(path)
    return path


@pytest.fixture
def conn(db_path: Path):
    connection = database.get_connection(db_path)
    yield connection
    connection.close()


def test_init_creates_both_tables(conn: sqlite3.Connection) -> None:
    tables = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert {"customers", "transactions"} <= tables


def test_transactions_columns(conn: sqlite3.Connection) -> None:
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(transactions)")]
    assert columns == [
        "id",
        "customer_id",
        "type",
        "credit_amount",
        "cash_amount",
        "items",
        "raw_transcript",
        "status",
        "created_at",
        "updated_at",
        "details",
    ]


def test_seed_adds_five_customers_with_expected_balances(conn: sqlite3.Connection) -> None:
    balances = {c["name"]: c["balance"] for c in database.list_customers(conn)}
    assert balances == {
        "Ramesh Chacha": 300,
        "Sharma Ji": 450,
        "Suresh Yadav": 120,
        "Raju Verma": 200,
        "Raju Kumar": 80,
    }


def test_seed_is_idempotent(db_path: Path, conn: sqlite3.Connection) -> None:
    database.init_db(db_path)
    database.init_db(db_path)
    assert len(database.list_customers(conn)) == 5


def test_seed_skips_non_empty_table(tmp_path: Path) -> None:
    conn = database.get_connection(tmp_path / "other.db")
    database.create_schema(conn)
    conn.execute("INSERT INTO customers (name, balance) VALUES ('Mohan', 10)")
    conn.commit()
    assert database.seed_customers(conn) == 0
    assert [c["name"] for c in database.list_customers(conn)] == ["Mohan"]
    conn.close()


def test_phones_are_valid_indian_mobiles(conn: sqlite3.Connection) -> None:
    for customer in database.list_customers(conn):
        assert re.fullmatch(r"[6-9]\d{9}", customer["phone"]), customer


def test_aliases_decode_to_lists(conn: sqlite3.Connection) -> None:
    for customer in database.list_customers(conn):
        assert isinstance(customer["aliases"], list) and customer["aliases"]


def test_both_rajus_share_the_raju_alias(conn: sqlite3.Connection) -> None:
    rajus = [c["name"] for c in database.list_customers(conn) if "Raju" in c["aliases"]]
    assert sorted(rajus) == ["Raju Kumar", "Raju Verma"]


def test_customers_sorted_by_highest_balance(conn: sqlite3.Connection) -> None:
    balances = [c["balance"] for c in database.list_customers(conn)]
    assert balances == sorted(balances, reverse=True)


def _insert_transaction(conn: sqlite3.Connection, **overrides) -> None:
    now = database.now_utc_iso()
    values = {
        "customer_id": 1,
        "type": "credit",
        "credit_amount": 150,
        "cash_amount": 0,
        "status": "saved",
        "created_at": now,
        "updated_at": now,
    } | overrides
    conn.execute(
        "INSERT INTO transactions (customer_id, type, credit_amount, cash_amount, status,"
        " created_at, updated_at) VALUES (:customer_id, :type, :credit_amount,"
        " :cash_amount, :status, :created_at, :updated_at)",
        values,
    )


def test_valid_transaction_inserts(conn: sqlite3.Connection) -> None:
    _insert_transaction(conn)
    (count,) = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()
    assert count == 1


def test_open_follow_up_allows_null_customer(conn: sqlite3.Connection) -> None:
    _insert_transaction(conn, customer_id=None, status="needs_clarification")


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "bogus"},
        {"type": "refund"},
        {"credit_amount": -5},
        {"customer_id": 999},
    ],
)
def test_invalid_transactions_rejected(conn: sqlite3.Connection, overrides: dict) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        _insert_transaction(conn, **overrides)


def test_migration_adds_details_column(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE transactions (id INTEGER PRIMARY KEY, customer_id INTEGER, type TEXT,"
        " credit_amount INTEGER, cash_amount INTEGER, items TEXT, raw_transcript TEXT,"
        " status TEXT, created_at TEXT, updated_at TEXT);"
    )
    conn.close()
    database.init_db(path)
    conn = database.get_connection(path)
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(transactions)")]
    conn.close()
    assert "details" in columns


def test_migration_rebuilds_old_type_constraint_and_keeps_rows(tmp_path: Path) -> None:
    path = tmp_path / "old_types.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
        " aliases TEXT NOT NULL DEFAULT '[]', phone TEXT, balance INTEGER NOT NULL DEFAULT 0);"
        "CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER,"
        " type TEXT NOT NULL CHECK (type IN ('credit','payment','mixed','balance_check')),"
        " credit_amount INTEGER NOT NULL DEFAULT 0, cash_amount INTEGER NOT NULL DEFAULT 0,"
        " items TEXT NOT NULL DEFAULT '[]', raw_transcript TEXT, status TEXT NOT NULL,"
        " created_at TEXT NOT NULL, updated_at TEXT NOT NULL, details TEXT NOT NULL DEFAULT '{}');"
        "INSERT INTO customers (name, balance) VALUES ('Old', 10);"
        "INSERT INTO transactions (customer_id, type, credit_amount, status, created_at, updated_at)"
        " VALUES (1, 'credit', 10, 'saved', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');"
    )
    conn.close()
    database.init_db(path)
    conn = database.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
    now = database.now_utc_iso()
    database.insert_transaction(conn, customer_id=None, type="add_customer", status="needs_confirmation", now=now)
    conn.commit()
    assert {r["type"] for r in conn.execute("SELECT type FROM transactions")} == {"credit", "add_customer"}
    database.init_db(path)  # idempotent
    conn.close()
