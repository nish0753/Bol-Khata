"""Bol-Khata FastAPI app: routes only.

Rules live in ledger.py, wording in replies.py, SQL in database.py, AI in
parser.py (see docs/context/architecture.md).
"""

import logging
import os
import sqlite3
from pathlib import Path
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

import dashboard
import database
import ledger
import parser as voice_parser
import replies
import tts

load_dotenv()
logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    database.init_db()
    yield


app = FastAPI(title="Bol-Khata API", lifespan=lifespan)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- dependencies ------------------------------------------------------------


def get_db() -> Iterator[sqlite3.Connection]:
    conn = database.get_connection()
    try:
        yield conn
    finally:
        conn.close()


def get_parser() -> Callable[..., voice_parser.ParseResult]:
    return voice_parser.parse_command


# --- response shape ----------------------------------------------------------


class CommandResponse(BaseModel):
    """Every mutating endpoint returns this, so the UI re-renders from one response."""

    status: ledger.OutcomeStatus
    reply: str
    suggestions: list[str] = Field(default_factory=list)
    transaction_id: int | None = None
    changed_customer_id: int | None = None
    change: str | None = None
    transcript: str | None = None
    intent: str | None = None
    confidence: float | None = None
    dashboard: dict[str, Any]


def respond(
    conn: sqlite3.Connection,
    outcome: ledger.Outcome,
    parse: voice_parser.ParseResult | None = None,
) -> CommandResponse:
    return CommandResponse(
        **outcome.model_dump(),
        transcript=parse.transcript if parse else None,
        intent=parse.intent if parse else None,
        confidence=parse.confidence if parse else None,
        dashboard=dashboard.build_dashboard(conn),
    )


# --- routes ------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/dashboard")
def get_dashboard(conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return dashboard.build_dashboard(conn)


class CustomerResponse(CommandResponse):
    similar: list[str] = Field(default_factory=list)
    customer_id: int | None = None


def _phone(value: str | None) -> str | None:
    try:
        return ledger.normalize_phone(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class NewCustomer(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    phone: str | None = Field(default=None, max_length=20)
    aliases: list[str] = Field(default_factory=list, max_length=12)
    opening_balance: int = Field(default=0, ge=0)
    force: bool = False  # create even though a similar name / same phone exists
    confirmed: bool = False  # opening balance above ₹10,000


class CustomerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    phone: str | None = Field(default=None, max_length=20)
    aliases: list[str] | None = Field(default=None, max_length=12)
    force: bool = False


def _customer_response(conn: sqlite3.Connection, outcome: ledger.CustomerOutcome) -> Any:
    body = CustomerResponse(**outcome.model_dump(), dashboard=dashboard.build_dashboard(conn))
    if outcome.status in ("similar", "needs_confirmation"):
        return JSONResponse(status_code=409, content=body.model_dump())
    if outcome.status == "not_editable":
        return JSONResponse(status_code=404, content=body.model_dump())
    return body


@app.post("/api/customers", response_model=CustomerResponse)
def create_customer(customer: NewCustomer, conn: sqlite3.Connection = Depends(get_db)) -> Any:
    """Open a new khata. 409 'similar' asks the shopkeeper to confirm with force=true."""
    if not customer.name.strip():
        raise HTTPException(status_code=422, detail="Name is required")
    outcome = ledger.add_customer(
        conn,
        name=customer.name,
        phone=_phone(customer.phone),
        aliases=customer.aliases,
        opening_balance=customer.opening_balance,
        force=customer.force,
        confirmed=customer.confirmed,
    )
    return _customer_response(conn, outcome)


@app.patch("/api/customers/{customer_id}", response_model=CustomerResponse)
def edit_customer(customer_id: int, patch: CustomerPatch, conn: sqlite3.Connection = Depends(get_db)) -> Any:
    """Change a customer's name, phone or nicknames (never the balance)."""
    if patch.name is not None and not patch.name.strip():
        raise HTTPException(status_code=422, detail="Name cannot be blank")
    fields = patch.model_fields_set
    outcome = ledger.update_customer(
        conn,
        customer_id,
        name=patch.name,
        phone=_phone(patch.phone) if "phone" in fields else None,
        phone_given="phone" in fields,
        aliases=patch.aliases,
        force=patch.force,
    )
    return _customer_response(conn, outcome)


class LanguageChoice(BaseModel):
    language: str


@app.get("/api/settings")
def get_settings(conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    return {"language": ledger.current_language(conn), "languages": replies.language_options()}


@app.put("/api/settings", response_model=CommandResponse)
def put_settings(choice: LanguageChoice, conn: sqlite3.Connection = Depends(get_db)) -> Any:
    """Switch the app language: UI, spoken replies, voice and WhatsApp messages."""
    if not ledger.set_language(conn, choice.language):
        raise HTTPException(status_code=422, detail="Unknown language")
    language = ledger.current_language(conn)
    outcome = ledger.Outcome(status="updated", reply=replies.say("language_changed", language))
    return respond(conn, outcome)


@app.get("/api/customers/{customer_id}")
def get_customer_profile(customer_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, Any]:
    """A customer's profile: balance, totals and date-wise history."""
    profile = dashboard.build_customer_profile(conn, customer_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return profile


@app.post("/api/voice-command", response_model=CommandResponse)
def voice_command(
    audio: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    conn: sqlite3.Connection = Depends(get_db),
    parse_command: Callable[..., voice_parser.ParseResult] = Depends(get_parser),
) -> Any:
    """Accept recorded audio or text, parse it, apply the ledger rules."""
    if (audio is None) == (text is None):
        raise HTTPException(status_code=422, detail="Send exactly one of 'audio' or 'text'")

    kwargs: dict[str, Any] = {
        "context": ledger.build_parse_context(conn),
        "language": ledger.current_language(conn),
    }
    if audio is not None:
        data = audio.file.read(MAX_AUDIO_BYTES + 1)
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Audio is larger than 10 MB")
        if not data:
            raise HTTPException(status_code=422, detail="Audio is empty")
        kwargs |= {"audio": data, "mime_type": audio.content_type}
    else:
        kwargs["text"] = text

    try:
        parse = parse_command(**kwargs)
    except voice_parser.ParserUnavailable as exc:
        logger.error("Parser unavailable: %s", exc)
        key = "key_missing" if isinstance(exc, voice_parser.ParserKeyMissing) else "service_down"
        outcome = ledger.Outcome(status="error", reply=replies.say(key, ledger.current_language(conn)))
        body = respond(conn, outcome)
        return JSONResponse(status_code=503, content=body.model_dump())

    outcome = ledger.apply_parse(conn, parse)
    return respond(conn, outcome, parse)


@app.post("/api/undo-last", response_model=CommandResponse)
def undo_last(conn: sqlite3.Connection = Depends(get_db)) -> CommandResponse:
    """Reverse the most recent saved entry if it was saved in the last 30 seconds."""
    return respond(conn, ledger.undo_last(conn))


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=tts.MAX_TEXT_CHARS)


@app.post("/api/tts")
def text_to_speech(request: SpeechRequest, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Spoken reply as MP3 (Sarvam, cached). 503 tells the browser to use its own voice."""
    speech = replies.LANGUAGE_INFO[ledger.current_language(conn)]["speech"]
    try:
        audio = tts.synthesize(request.text, language_code=speech)
    except tts.TTSUnavailable as exc:
        logger.warning("TTS unavailable: %s", exc)
        return JSONResponse(status_code=503, content={"detail": str(exc)})
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/tts/usage")
def tts_usage() -> dict[str, int]:
    """Characters sent to Sarvam so far, against the configured budget."""
    return {"chars_used": tts.chars_used(), "budget": int(os.getenv("SARVAM_CHAR_BUDGET", "30000"))}


class ManualItem(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = None
    amount: int | None = Field(default=None, ge=0)


class ManualEntry(BaseModel):
    customer_id: int
    type: Literal["credit", "payment", "mixed"]
    credit_amount: int = Field(default=0, ge=0)
    cash_amount: int = Field(default=0, ge=0)
    items: list[ManualItem] = Field(default_factory=list)
    confirmed: bool = False


@app.post("/api/transactions", response_model=CommandResponse)
def create_transaction(entry: ManualEntry, conn: sqlite3.Connection = Depends(get_db)) -> Any:
    """Add udhaar / jama by hand (keypad). Above ₹10,000 needs confirmed=true."""
    if database.get_customer(conn, entry.customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    outcome = ledger.add_manual_entry(
        conn,
        entry.customer_id,
        entry_type=entry.type,
        credit_amount=entry.credit_amount,
        cash_amount=entry.cash_amount,
        items=[item.model_dump() for item in entry.items],
        confirmed=entry.confirmed,
    )
    body = respond(conn, outcome)
    if outcome.status in ("not_editable", "needs_confirmation"):
        return JSONResponse(status_code=409, content=body.model_dump())
    return body


class TransactionPatch(BaseModel):
    credit_amount: int | None = Field(default=None, ge=0)
    cash_amount: int | None = Field(default=None, ge=0)
    delete: bool = False


@app.patch("/api/transactions/{transaction_id}", response_model=CommandResponse)
def patch_transaction(
    transaction_id: int,
    patch: TransactionPatch,
    conn: sqlite3.Connection = Depends(get_db),
) -> Any:
    """Manually fix an entry's amount, or delete it, from the dashboard."""
    if database.get_transaction(conn, transaction_id) is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if patch.delete:
        outcome = ledger.delete_transaction(conn, transaction_id)
    elif patch.credit_amount is None and patch.cash_amount is None:
        raise HTTPException(status_code=422, detail="Send credit_amount, cash_amount or delete")
    else:
        outcome = ledger.edit_transaction(
            conn, transaction_id, credit_amount=patch.credit_amount, cash_amount=patch.cash_amount
        )
    body = respond(conn, outcome)
    if outcome.status == "not_editable":
        return JSONResponse(status_code=409, content=body.model_dump())
    return body


# --- built frontend (production: one Cloud Run service serves app + API) -------------

FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST") or Path(__file__).resolve().parent.parent / "frontend" / "dist")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str) -> Response:
    """Serve the React build; unknown non-API paths get index.html (single-page app)."""
    dist = FRONTEND_DIST.resolve()
    if path.startswith("api/") or not (dist / "index.html").is_file():
        raise HTTPException(status_code=404)
    file = (dist / path).resolve()
    if path and file.is_file() and dist in file.parents:
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(file, headers={"Cache-Control": cache})
    return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
