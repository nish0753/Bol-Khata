"""Parser tests. Offline by default; set RUN_LIVE=1 (and GEMINI_API_KEY) for live cases."""

import json
import os
from pathlib import Path

import pytest

import database
import parser as voice_parser
from parser import CustomerRef, OpenFollowUp, ParseContext, ParseResult, ParserUnavailable

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "voice_commands.json").read_text())

CUSTOMERS = [CustomerRef(name=c["name"], aliases=c["aliases"]) for c in database.SEED_CUSTOMERS]


class FakeClient:
    def __init__(self, raw: str | None) -> None:
        self.raw = raw
        self.calls: list[dict] = []

    def generate(self, system_prompt, user_message, audio, mime_type):
        self.calls.append(
            {"system": system_prompt, "user": user_message, "audio": audio, "mime": mime_type}
        )
        return self.raw


def good_json(**overrides) -> str:
    data = {
        "intent": "credit",
        "customer_name": "Ramesh Chacha",
        "credit_amount": 150,
        "cash_amount": 0,
        "total_amount": None,
        "items": ["cheeni", "tel"],
        "confidence": 0.95,
        "reply": "Ramesh Chacha ke khaate mein 150 rupaye udhaar likh diya.",
        "confirmation": None,
        "transcript": None,
    } | overrides
    return json.dumps(data, ensure_ascii=False)


# --- validation ------------------------------------------------------------


def test_valid_output_parses() -> None:
    client = FakeClient(good_json())
    result = voice_parser.parse_command(text="Ramesh chacha ko 150", client=client)
    assert result.intent == "credit"
    assert result.credit_amount == 150
    assert [item.name for item in result.items] == ["cheeni", "tel"]


def test_text_becomes_transcript_when_model_omits_it() -> None:
    result = voice_parser.parse_command(text="Ramesh chacha ko 150", client=FakeClient(good_json()))
    assert result.transcript == "Ramesh chacha ko 150"


def test_code_fenced_json_is_accepted() -> None:
    raw = "```json\n" + good_json() + "\n```"
    result = voice_parser.parse_command(text="x", client=FakeClient(raw))
    assert result.confidence == 0.95


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "not json at all",
        "[1, 2, 3]",
        good_json(intent="refund"),
        good_json(credit_amount=-50),
        good_json(confidence=1.7),
        good_json(extra_key="nope"),
        good_json(credit_amount="dedh sau"),
    ],
)
def test_invalid_output_becomes_low_confidence(raw) -> None:
    result = voice_parser.parse_command(text="kuch bhi", client=FakeClient(raw))
    assert result.intent == "clarify"
    assert result.confidence == 0.0
    assert result.reply == voice_parser.UNCLEAR_REPLY["hinglish"]


def test_blank_text_is_unclear_without_calling_model() -> None:
    client = FakeClient(good_json())
    result = voice_parser.parse_command(text="   ", client=client)
    assert result.confidence == 0.0
    assert client.calls == []


def test_exactly_one_input_required() -> None:
    with pytest.raises(ValueError):
        voice_parser.parse_command(client=FakeClient(good_json()))
    with pytest.raises(ValueError):
        voice_parser.parse_command(text="a", audio=b"b", client=FakeClient(good_json()))


# --- prompt and context ----------------------------------------------------


def test_prompt_teaches_numbers_and_vocabulary() -> None:
    prompt = voice_parser.build_system_prompt("hinglish")
    for phrase in ["dedh sau", "= 150", "sawa sau", "= 125", "dhai sau", "= 250", "paune do sau", "= 175"]:
        assert phrase in prompt
    for word in ["udhaar", "baaki", "likh do", "jama", "wapas"]:
        assert word in prompt
    for intent in ["credit", "payment", "mixed", "balance_check", "undo", "clarify"]:
        assert intent in prompt


def test_reply_script_switch(monkeypatch) -> None:
    assert "Roman script" in voice_parser.build_system_prompt("hinglish")
    assert "Devanagari script" in voice_parser.build_system_prompt("hi")
    monkeypatch.setenv("REPLY_SCRIPT", "devanagari")
    result = voice_parser.parse_command(text="kuch", client=FakeClient("bad"))
    assert result.reply == voice_parser.UNCLEAR_REPLY["hi"]


def test_context_sends_names_but_never_balances_or_phones() -> None:
    client = FakeClient(good_json())
    voice_parser.parse_command(
        text="Raju Verma",
        context=ParseContext(
            customers=CUSTOMERS,
            open_follow_up=OpenFollowUp(
                status="needs_clarification",
                question="Kaun se Raju?",
                candidates=["Raju Verma", "Raju Kumar"],
                credit_amount=80,
            ),
        ),
        client=client,
    )
    user = client.calls[0]["user"]
    assert "Raju Verma" in user and "राजू कुमार" in user
    assert "needs_clarification" in user
    for c in database.SEED_CUSTOMERS:
        assert c["phone"] not in user
    assert "balance" not in user


def test_audio_goes_to_gemini_directly_by_default(monkeypatch) -> None:
    monkeypatch.delenv("STT_PROVIDER", raising=False)
    client = FakeClient(good_json(transcript="Ramesh chacha ko 150"))
    result = voice_parser.parse_command(audio=b"\x00\x01", mime_type="audio/webm", client=client)
    assert client.calls[0]["audio"] == b"\x00\x01"
    assert client.calls[0]["mime"] == "audio/webm"
    assert result.transcript == "Ramesh chacha ko 150"


def test_openai_stt_transcribes_then_parses_text(monkeypatch) -> None:
    monkeypatch.setenv("STT_PROVIDER", "openai")
    monkeypatch.setattr(voice_parser, "transcribe_openai", lambda audio, mime: "Suresh 200 ka samaan")
    client = FakeClient(good_json())
    result = voice_parser.parse_command(audio=b"x", mime_type="audio/webm", client=client)
    assert client.calls[0]["audio"] is None
    assert "Suresh 200 ka samaan" in client.calls[0]["user"]
    assert result.transcript == "Suresh 200 ka samaan"


def test_wispr_not_integrated_yet(monkeypatch) -> None:
    monkeypatch.setenv("STT_PROVIDER", "wispr")
    with pytest.raises(ParserUnavailable):
        voice_parser.parse_command(audio=b"x", client=FakeClient(good_json()))


def test_missing_gemini_key_raises(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ParserUnavailable):
        voice_parser.parse_command(text="Ramesh ko 150")


def test_fixture_file_is_well_formed() -> None:
    fields = set(ParseResult.model_fields) | {"max_confidence"}
    for case in FIXTURES["cases"]:
        assert set(case["expected"]) <= fields, case["id"]
        if "open_follow_up" in case:
            OpenFollowUp.model_validate(case["open_follow_up"])


# --- live answer-key run ---------------------------------------------------


def _matches(result: ParseResult, expected: dict) -> list[str]:
    problems = []
    for key, want in expected.items():
        if key == "max_confidence":
            if result.confidence > want:
                problems.append(f"confidence {result.confidence} > {want}")
            continue
        got = getattr(result, key)
        if key == "customer_name":
            if not got or want not in got.lower():
                problems.append(f"customer_name {got!r} does not contain {want!r}")
        elif key == "items":
            by_name = {i.name.lower(): i for i in got}
            for expected_item in want:
                spec = expected_item if isinstance(expected_item, dict) else {"name": expected_item}
                match = next((i for n, i in by_name.items() if spec["name"] in n), None)
                if match is None:
                    problems.append(f"items {[i.name for i in got]} missing {spec['name']!r}")
                    continue
                for field in ("quantity", "unit", "amount"):
                    if field in spec and getattr(match, field) != spec[field]:
                        problems.append(f"item {spec['name']} {field} {getattr(match, field)!r} != {spec[field]!r}")
        elif key in ("credit_amount", "cash_amount") and want == 0:
            if got not in (0, None):
                problems.append(f"{key} {got} != 0")
        elif got != want:
            problems.append(f"{key} {got!r} != {want!r}")
    return problems


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call Gemini")
@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda c: c["id"])
def test_live_answer_key(case) -> None:
    from dotenv import load_dotenv

    load_dotenv()
    follow_up = case.get("open_follow_up")
    context = ParseContext(
        customers=CUSTOMERS,
        open_follow_up=OpenFollowUp.model_validate(follow_up) if follow_up else None,
    )
    result = voice_parser.parse_command(text=case["text"], context=context)
    problems = _matches(result, case["expected"])
    assert not problems, f"{case['id']}: {problems}\n{result.model_dump_json(indent=2)}"


# --- Gemini model fallback -------------------------------------------------


class _FakeModels:
    def __init__(self, outcomes: dict) -> None:
        self.outcomes = outcomes
        self.calls: list[tuple[str, object]] = []

    def generate_content(self, *, model, contents, config):
        self.calls.append((model, config.thinking_config))
        outcome = self.outcomes[model]
        if callable(outcome):
            outcome = outcome(config)
        if isinstance(outcome, Exception):
            raise outcome
        return type("R", (), {"text": outcome})()


def _gemini(models: list[str], outcomes: dict, thinking: str | None = "minimal"):
    client = voice_parser.GeminiClient.__new__(voice_parser.GeminiClient)
    client._models = models
    client._thinking_level = thinking
    client._client = type("C", (), {"models": _FakeModels(outcomes)})()
    return client


def _api_error(code: int, message: str = "x"):
    from google.genai import errors

    return errors.APIError(code, {"error": {"code": code, "message": message, "status": "S"}})


@pytest.mark.parametrize("code", [404, 429, 503])
def test_falls_back_to_next_model(code) -> None:
    client = _gemini(["a", "b"], {"a": _api_error(code), "b": good_json()})
    assert client.generate("sys", "user", None, None) == good_json()
    assert [m for m, _ in client._client.models.calls] == ["a", "b"]


def test_all_models_down_raises_unavailable() -> None:
    client = _gemini(["a", "b"], {"a": _api_error(503), "b": _api_error(429)})
    with pytest.raises(ParserUnavailable, match="All Gemini models unavailable"):
        client.generate("sys", "user", None, None)


def test_auth_error_does_not_fall_back() -> None:
    client = _gemini(["a", "b"], {"a": _api_error(403), "b": good_json()})
    with pytest.raises(ParserUnavailable):
        client.generate("sys", "user", None, None)
    assert len(client._client.models.calls) == 1


def test_unsupported_thinking_level_retries_without_it() -> None:
    def reject_thinking(config):
        if config.thinking_config is not None:
            return _api_error(400, "Thinking level MINIMAL is not supported for this model.")
        return good_json()

    client = _gemini(["a"], {"a": reject_thinking})
    assert client.generate("sys", "user", None, None) == good_json()
    assert [t is None for _, t in client._client.models.calls] == [False, True]


def test_default_model_chain(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODEL", "m1")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "m2, m1 ,m3")
    client = voice_parser.default_llm_client()
    assert client._models == ["m1", "m2", "m3"]


# --- structured items --------------------------------------------------------


def test_items_with_quantity_unit_amount() -> None:
    raw = good_json(items=[
        {"name": "chini", "quantity": 1, "unit": "kilo", "amount": 50},
        {"name": "sarson tel", "quantity": 1, "unit": "Litre", "amount": 180},
        {"name": "doodh", "quantity": None, "unit": None, "amount": None},
    ])
    result = voice_parser.parse_command(text="x", client=FakeClient(raw))
    assert [(i.name, i.quantity, i.unit, i.amount) for i in result.items] == [
        ("chini", 1.0, "kg", 50),
        ("sarson tel", 1.0, "l", 180),
        ("doodh", None, None, None),
    ]


def test_plain_string_items_still_accepted() -> None:
    result = voice_parser.parse_command(text="x", client=FakeClient(good_json(items=["doodh"])))
    assert result.items[0].name == "doodh" and result.items[0].amount is None


@pytest.mark.parametrize("bad_item", [{"name": "x", "amount": -5}, {"name": "x", "quantity": 0}, {"qty": 1}])
def test_invalid_items_become_low_confidence(bad_item) -> None:
    result = voice_parser.parse_command(text="x", client=FakeClient(good_json(items=[bad_item])))
    assert result.confidence == 0.0


def test_prompt_teaches_items_and_never_splitting_totals() -> None:
    prompt = voice_parser.build_system_prompt("hinglish")
    assert "1 kilo chini 50 ka" in prompt
    assert "NEVER split a total" in prompt
    assert "aadha = 0.5" in prompt


def test_english_language_prompt_and_unclear_reply() -> None:
    assert "simple Indian English" in voice_parser.build_system_prompt("en")
    result = voice_parser.parse_command(text="x", client=FakeClient("bad"), language="en")
    assert result.reply == voice_parser.UNCLEAR_REPLY["en"]


@pytest.mark.parametrize("env, expected", [({"APP_LANGUAGE": "en"}, "en"), ({"REPLY_SCRIPT": "devanagari"}, "hi"),
                                           ({"REPLY_SCRIPT": "roman"}, "hinglish"), ({"APP_LANGUAGE": "kn"}, "hinglish")])
def test_default_language(monkeypatch, env, expected) -> None:
    monkeypatch.delenv("APP_LANGUAGE", raising=False)
    monkeypatch.setenv("REPLY_SCRIPT", "roman")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert voice_parser.default_language() == expected
