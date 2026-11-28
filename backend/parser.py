"""Voice-to-JSON agent: audio or text in, strict parse result out.

Boundary (docs/context/architecture.md):
- No database access. The caller passes customer names/aliases and any open
  follow-up as context; balances and phone numbers are never sent.
- Returns a validated ParseResult. It never decides whether to save.
- Invalid or non-JSON model output becomes a low-confidence result.
- Provider/config failures raise ParserUnavailable.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

logger = logging.getLogger(__name__)

Intent = Literal["credit", "payment", "mixed", "balance_check", "undo", "clarify", "add_customer"]
# App languages: hi = Hindi (Devanagari), hinglish = Hindi in Roman letters, en = Indian English.
# Add a language here, in replies.TEMPLATES and in the frontend i18n file.
Language = Literal["hi", "hinglish", "en"]
LANGUAGES: tuple[Language, ...] = ("hi", "hinglish", "en")

UNCLEAR_REPLY: dict[Language, str] = {
    "hinglish": "Awaaz saaf nahi aayi, kripya dobara boliye.",
    "hi": "आवाज़ साफ़ नहीं आई, कृपया दोबारा बोलिए।",
    "en": "Sorry, I couldn't hear that clearly. Please say it again.",
}


class ParserUnavailable(RuntimeError):
    """The AI provider is not configured or could not be reached."""


class ParserKeyMissing(ParserUnavailable):
    """The API key for the chosen provider is not set (the app still runs; voice is off)."""


def voice_key_set() -> bool:
    """True when the key that voice commands need is present."""
    if os.getenv("STT_PROVIDER", "gemini").strip().lower() == "openai" and not os.getenv("OPENAI_API_KEY"):
        return False
    return bool(os.getenv("GEMINI_API_KEY"))


UNIT_ALIASES = {
    "kg": "kg", "kilo": "kg", "kilogram": "kg", "kgs": "kg", "किलो": "kg",
    "g": "g", "gm": "g", "gram": "g", "grams": "g", "ग्राम": "g",
    "l": "l", "ltr": "l", "litre": "l", "liter": "l", "लीटर": "l",
    "ml": "ml", "millilitre": "ml",
    "pc": "pc", "pcs": "pc", "piece": "pc", "pieces": "pc", "nag": "pc",
    "packet": "packet", "pkt": "packet", "packets": "packet", "पैकेट": "packet",
    "dozen": "dozen", "darjan": "dozen", "दर्जन": "dozen",
}


class Item(BaseModel):
    """One purchased item. Amount is set only when its price was spoken."""

    model_config = ConfigDict(extra="forbid")

    name: str
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = None
    amount: int | None = Field(default=None, ge=0)

    @field_validator("unit", mode="before")
    @classmethod
    def _normalize_unit(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        cleaned = value.strip().lower().rstrip(".")
        return UNIT_ALIASES.get(cleaned, cleaned) or None


def _coerce_items(value: Any) -> Any:
    """Accept plain strings (older data, simple model output) as item names."""
    if isinstance(value, list):
        return [{"name": v} if isinstance(v, str) else v for v in value]
    return value


class ParseResult(BaseModel):
    """Strict parser output. Extra keys from the model are rejected."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    customer_name: str | None = None
    credit_amount: int | None = Field(default=None, ge=0)
    cash_amount: int | None = Field(default=None, ge=0)
    total_amount: int | None = Field(default=None, ge=0)
    items: list[Item] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reply: str
    confirmation: Literal["yes", "no"] | None = None
    transcript: str | None = None
    phone: str | None = None  # add_customer: spoken mobile number, digits only

    _items = field_validator("items", mode="before")(lambda cls, v: _coerce_items(v))


class CustomerRef(BaseModel):
    """What the parser may know about a customer: names only."""

    name: str
    aliases: list[str] = Field(default_factory=list)


class OpenFollowUp(BaseModel):
    """The open question the shopkeeper may be answering."""

    status: Literal[
        "pending_amount", "needs_clarification", "needs_confirmation", "needs_new_customer"
    ]
    question: str
    intent: Intent | None = None
    customer_name: str | None = None
    candidates: list[str] = Field(default_factory=list)
    credit_amount: int | None = None
    cash_amount: int | None = None
    total_amount: int | None = None
    items: list[Item] = Field(default_factory=list)
    phone: str | None = None

    _items = field_validator("items", mode="before")(lambda cls, v: _coerce_items(v))


class ParseContext(BaseModel):
    customers: list[CustomerRef] = Field(default_factory=list)
    open_follow_up: OpenFollowUp | None = None


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

# Vocabulary tables are data so Bhojpuri/Magahi terms can be added later.
SPOKEN_NUMBERS: dict[str, int] = {
    "sawa sau / सवा सौ": 125,
    "dedh sau / डेढ़ सौ": 150,
    "paune do sau / पौने दो सौ": 175,
    "dhai sau / ढाई सौ": 250,
    "sawa do sau / सवा दो सौ": 225,
    "saadhe teen sau / साढ़े तीन सौ": 350,
    "paune teen sau / पौने तीन सौ": 275,
    "dedh hazaar / डेढ़ हज़ार": 1500,
    "dhai hazaar / ढाई हज़ार": 2500,
    "pachaas / पचास": 50,
    "sau / सौ": 100,
    "hazaar / हज़ार": 1000,
}

CREDIT_WORDS = ["udhaar / उधार", "baaki / बाकी", "likh do / लिख दो", "khaate mein / खाते में"]
PAYMENT_WORDS = ["jama / जमा", "wapas / वापस", "de diye / दे दिए", "chuka diye / चुका दिए"]
UNDO_PHRASES = ["galat ho gaya / गलत हो गया", "pichla hatao / पिछला हटाओ", "cancel karo"]

SYSTEM_PROMPT = """\
You are the voice ledger agent of a kirana (grocery) shop in Bihar, India.
The shopkeeper speaks Hindi, Hinglish or Indian English to record credit (udhaar),
payments (jama) and balance questions. Turn each command into ONE JSON object.

Return ONLY JSON with exactly these keys:
{{
  "intent": "credit" | "payment" | "mixed" | "balance_check" | "undo" | "clarify",
  "customer_name": string or null,   // name as spoken, in Roman script if possible
  "credit_amount": integer or null,  // rupees added to the customer's udhaar
  "cash_amount": integer or null,    // rupees paid now in cash / jama
  "total_amount": integer or null,   // total bill when one is spoken (mixed entries)
  "items": [{{                        // each item mentioned, in speaking order
    "name": string,                  // Roman script, lowercase, e.g. "chini", "sarson tel"
    "quantity": number or null,      // e.g. 1, 0.5, 250
    "unit": "kg"|"g"|"l"|"ml"|"pc"|"packet"|"dozen"|null,
    "amount": integer or null        // ONLY if a price was spoken for this item
  }}],
  "confidence": number 0..1,         // how sure you are of intent, name AND amounts
  "reply": string,                   // short spoken reply for the shopkeeper
  "confirmation": "yes" | "no" | null,
  "transcript": string or null,      // what you heard, verbatim
  "phone": string or null            // add_customer only: mobile digits
}}

Intents:
- credit: goods given on udhaar. Words: {credit_words}.
- payment: the customer paid money towards their balance. Words: {payment_words}.
  Put the amount in cash_amount; credit_amount = 0.
- mixed: part paid in cash, rest on udhaar. Example: "200 ka samaan, 50 cash
  diya, baaki udhaar" -> total_amount 200, cash_amount 50, credit_amount 150.
  Always compute credit_amount = total_amount - cash_amount.
- balance_check: asking how much a customer owes ("kitna baaki hai").
- undo: remove the last entry. Phrases: {undo_phrases}.
- clarify: you cannot tell what is meant. Ask one short question in reply.
- add_customer: open a NEW khata. Words: naya customer / naya grahak / naya
  khata kholo / new customer / new account / नया ग्राहक / नया खाता.
  customer_name = the new person's name; phone = their mobile number as a
  string of digits only (e.g. "9876543210"), or null if not spoken;
  credit_amount = old dues ("purana baaki", "pehle ka baaki", "opening due")
  if spoken, else null. Example: "naya customer Mohan, number 98765 43210,
  purana baaki 500" -> add_customer, "Mohan", "9876543210", 500.
  Spoken digits: shoonya/zero = 0, ek = 1, do = 2, teen = 3, char = 4,
  paanch = 5, chhah/chhe = 6, saat = 7, aath = 8, nau = 9; "double 5" = 55,
  "triple 0" = 000. Keep every digit in order; never guess missing ones.
  A command that gives goods or money to an unknown name is NOT add_customer.

Spoken Indian numbers (convert to integer rupees):
{numbers}
Also: "sawa X sau" = X*100+25, "saadhe X sau" = X*100+50, "paune X sau" = X*100-25.
Digits and the ₹ sign are rupees. Never invent an amount: if none is spoken,
use null for the amounts.

Items and quantities:
- "1 kilo chini 50 ka" -> name "chini", quantity 1, unit "kg", amount 50.
  The number before kilo/litre/gram/packet is the quantity; the number
  with "ka/ki/ke/rupaye/₹" is the price.
- Quantity words: aadha = 0.5, paav = 0.25, sawa = 1.25, dedh = 1.5,
  dhai = 2.5; "dhai sau gram" = 250 g; "ek darjan" = 1 dozen.
- If no price is spoken for an item, its amount is null. NEVER split a total
  across items and never guess prices.
- If only item prices are spoken (no separate total), set credit_amount (or
  total_amount for mixed) to their sum.
- If a separate total is spoken, put the spoken total in credit_amount /
  total_amount exactly as said, even if the item prices add up to something
  else. Do not correct it.

Rules:
- For credit, cash_amount = 0. For payment, credit_amount = 0.
- Use the customer list to spell names the way the shop knows them, but keep
  the name as spoken if it is not in the list. Do not pick between two
  customers with the same spoken name; return the name exactly as spoken.
- If the speech is unclear, noisy, cut off or not a ledger command, set
  confidence below 0.5 and intent "clarify".
- reply: one short, polite sentence {script_rule}.
  Confirm what you understood, e.g. "Ramesh Chacha ke khaate mein 150 rupaye
  udhaar likh diya." Do not state balances; you do not know them.

Follow-up answers:
- If an open follow-up is given and the new speech answers it (a name, an
  amount, or haan/nahi), return the COMPLETE entry: merge the follow-up's
  intent, name, amounts and items with the answer.
- haan / ha / ji / theek hai / yes / okay / हां -> confirmation "yes".
  nahi / na / mat karo / no / नहीं -> confirmation "no".
- If the new speech is a different, complete command, ignore the follow-up.
"""


def _script_rule(language: Language) -> str:
    return {
        "hi": "in simple Hindi, written in Devanagari script",
        "hinglish": "in simple Hindi written in Roman script (Hinglish spelling), not Devanagari",
        "en": "in simple Indian English",
    }[language]


def build_system_prompt(script: Language) -> str:
    numbers = "\n".join(f"- {words} = {value}" for words, value in SPOKEN_NUMBERS.items())
    return SYSTEM_PROMPT.format(
        credit_words=", ".join(CREDIT_WORDS),
        payment_words=", ".join(PAYMENT_WORDS),
        undo_phrases=", ".join(UNDO_PHRASES),
        numbers=numbers,
        script_rule=_script_rule(script),
    )


def build_user_message(context: ParseContext, text: str | None) -> str:
    payload: dict[str, Any] = {
        "customers": [c.model_dump() for c in context.customers],
        "open_follow_up": context.open_follow_up.model_dump() if context.open_follow_up else None,
    }
    lines = ["Context:", json.dumps(payload, ensure_ascii=False)]
    if text is not None:
        lines += ["", "Shopkeeper said:", text]
    else:
        lines += ["", "The shopkeeper's speech is in the attached audio."]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Output validation
# ---------------------------------------------------------------------------


def unclear_result(script: Language, transcript: str | None = None) -> ParseResult:
    return ParseResult(
        intent="clarify",
        confidence=0.0,
        reply=UNCLEAR_REPLY[script],
        transcript=transcript,
    )


def _strip_code_fence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else ""
        raw = raw.rsplit("```", 1)[0]
    return raw.strip()


def validate_output(
    raw: str | None, script: Language, transcript: str | None = None
) -> ParseResult:
    """Parse the model's text into a ParseResult, or a low-confidence fallback."""
    if not raw:
        return unclear_result(script, transcript)
    try:
        data = json.loads(_strip_code_fence(raw))
        result = ParseResult.model_validate(data)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        logger.warning("Parser output rejected: %s", exc)
        return unclear_result(script, transcript)
    if result.transcript is None and transcript is not None:
        result = result.model_copy(update={"transcript": transcript})
    return result


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------


# Fast and cheap enough for a live soundbox (about 1.6 s with minimal thinking, 2026-11-28).
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_FALLBACKS = "gemini-3.5-flash,gemini-3.8-flash"


class LLMClient(Protocol):
    """Sends a prompt (plus optional audio) and returns the model's raw text."""

    def generate(
        self, system_prompt: str, user_message: str, audio: bytes | None, mime_type: str | None
    ) -> str | None: ...


FALLBACK_STATUS_CODES = {404, 429, 500, 503}  # retired, rate-limited, overloaded


class GeminiClient:
    """Tries each model in order; moves on when one is retired, overloaded or rate-limited."""

    def __init__(self, api_key: str, models: list[str], thinking_level: str | None) -> None:
        from google import genai
        from google.genai import types

        # Fail fast on a busy model (one attempt, 20 s timeout) so the next model gets a turn,
        # instead of the SDK's long built-in retry loop keeping the shopkeeper waiting.
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=20_000, retry_options=types.HttpRetryOptions(attempts=1)
            ),
        )
        self._models = models
        self._thinking_level = thinking_level

    def _config(self, system_prompt: str, with_thinking: bool) -> Any:
        from google.genai import types

        thinking = (
            types.ThinkingConfig(thinking_level=self._thinking_level.upper())
            if with_thinking and self._thinking_level
            else None
        )
        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0,
            thinking_config=thinking,
        )

    def generate(
        self, system_prompt: str, user_message: str, audio: bytes | None, mime_type: str | None
    ) -> str | None:
        from google.genai import errors, types

        contents: list[Any] = [user_message]
        if audio is not None:
            contents.append(types.Part.from_bytes(data=audio, mime_type=mime_type or "audio/wav"))

        failures: list[str] = []
        for model in self._models:
            with_thinking = True
            for _ in range(2):  # second try only when the model rejects the thinking level
                try:
                    response = self._client.models.generate_content(
                        model=model, contents=contents, config=self._config(system_prompt, with_thinking)
                    )
                    return response.text
                except errors.APIError as exc:
                    if exc.code == 400 and with_thinking and "thinking" in str(exc).lower():
                        with_thinking = False
                        continue
                    failures.append(f"{model}: {exc.code} {exc.status}")
                    if exc.code in FALLBACK_STATUS_CODES:
                        logger.warning("Gemini model %s unavailable (%s); trying next", model, exc.code)
                        break
                    raise ParserUnavailable(f"Gemini request failed: {exc}") from exc
                except Exception as exc:  # network
                    raise ParserUnavailable(f"Gemini request failed: {exc}") from exc
        raise ParserUnavailable("All Gemini models unavailable: " + "; ".join(failures))


def transcribe_openai(audio: bytes, mime_type: str | None) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ParserKeyMissing("STT_PROVIDER=openai but OPENAI_API_KEY is empty")
    from openai import OpenAI

    extension = (mime_type or "audio/webm").split("/")[-1].split(";")[0]
    try:
        result = OpenAI(api_key=api_key).audio.transcriptions.create(
            model=os.getenv("OPENAI_STT_MODEL", "gpt-4o-mini-transcribe"),
            file=(f"audio.{extension}", audio, mime_type or "audio/webm"),
            language="hi",
        )
    except Exception as exc:
        raise ParserUnavailable(f"OpenAI transcription failed: {exc}") from exc
    return result.text


def transcribe_wispr(audio: bytes, mime_type: str | None) -> str:
    raise ParserUnavailable("Wispr Flow is not integrated yet; use STT_PROVIDER=gemini")


def default_llm_client() -> LLMClient:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ParserKeyMissing("GEMINI_API_KEY is empty; add it to backend/.env")
    primary = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    fallbacks = os.getenv("GEMINI_FALLBACK_MODELS", DEFAULT_GEMINI_FALLBACKS)
    models = [primary] + [m.strip() for m in fallbacks.split(",") if m.strip() and m.strip() != primary]
    thinking = os.getenv("GEMINI_THINKING_LEVEL", "minimal").strip() or None
    return GeminiClient(api_key, models, thinking)


def default_language() -> Language:
    """Language used until one is chosen in the app (APP_LANGUAGE, or legacy REPLY_SCRIPT)."""
    value = os.getenv("APP_LANGUAGE", "").strip().lower()
    if value in LANGUAGES:
        return value  # type: ignore[return-value]
    legacy = os.getenv("REPLY_SCRIPT", "roman").strip().lower()
    return "hi" if legacy == "devanagari" else "en" if legacy == "en" else "hinglish"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def parse_command(
    *,
    text: str | None = None,
    audio: bytes | None = None,
    mime_type: str | None = None,
    context: ParseContext | None = None,
    client: LLMClient | None = None,
    language: Language | None = None,
) -> ParseResult:
    """Parse one shopkeeper command (text or audio) into a ParseResult."""
    if (text is None) == (audio is None):
        raise ValueError("Pass exactly one of text or audio")
    context = context or ParseContext()
    script = language or default_language()

    if text is not None and not text.strip():
        return unclear_result(script)

    transcript: str | None = text
    provider = os.getenv("STT_PROVIDER", "gemini").lower()
    if audio is not None and provider in ("openai", "wispr"):
        transcribe = transcribe_openai if provider == "openai" else transcribe_wispr
        transcript = transcribe(audio, mime_type)
        if not transcript.strip():
            return unclear_result(script)
        text, audio = transcript, None

    client = client or default_llm_client()
    raw = client.generate(build_system_prompt(script), build_user_message(context, text), audio, mime_type)
    return validate_output(raw, script, transcript)
