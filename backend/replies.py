"""Every user-facing sentence: spoken replies and WhatsApp confirmations.

Kept in one place, keyed by app language (hi, hinglish, en), so a new language
(e.g. Kannada) or dialect (Bhojpuri, Magahi) is added here and nowhere else.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from parser import LANGUAGES, UNCLEAR_REPLY, Language

IST = ZoneInfo("Asia/Kolkata")

# Shown in the language picker; `speech` is the BCP-47 code for text-to-speech.
LANGUAGE_INFO: dict[Language, dict[str, str]] = {
    "hi": {"label": "Hindi", "native": "हिन्दी", "speech": "hi-IN"},
    "hinglish": {"label": "Hinglish", "native": "Hinglish (Roman)", "speech": "hi-IN"},
    "en": {"label": "English (India)", "native": "English", "speech": "en-IN"},
}


def language_options() -> list[dict[str, str]]:
    return [{"code": code, **LANGUAGE_INFO[code]} for code in LANGUAGES]
UNIT_LABELS = {"kg": "kg", "g": "g", "l": "L", "ml": "ml", "pc": "pc", "packet": "packet", "dozen": "dozen"}

TEMPLATES: dict[str, dict[Language, str]] = {
    "saved_credit": {
        "hinglish": "{name} ke khaate mein {credit} udhaar likh diya.",
        "hi": "{name} के खाते में {credit} उधार लिख दिया।",
        "en": "{credit} added as credit to {name}'s account.",
    },
    "saved_mixed": {
        "hinglish": "{name}: {total} ka samaan, {cash} nakad mile, {credit} udhaar likh diya.",
        "hi": "{name}: {total} का सामान, {cash} नकद मिले, {credit} उधार लिख दिया।",
        "en": "{name}: {total} bill, {cash} received in cash, {credit} added as credit.",
    },
    "saved_payment": {
        "hinglish": "{name} se {cash} jama ho gaye.",
        "hi": "{name} से {cash} जमा हो गए।",
        "en": "{cash} received from {name}.",
    },
    "which_customer": {
        "hinglish": "Kaun se {spoken}? {options}?",
        "hi": "कौन से {spoken}? {options}?",
        "en": "Which {spoken}? {options}?",
    },
    "missing_name": {
        "hinglish": "Kiske khaate mein likhun?",
        "hi": "किसके खाते में लिखूं?",
        "en": "Whose account should I add this to?",
    },
    "new_customer": {
        "hinglish": "{spoken} naam ka koi khata nahi mila. Naya khata banaun? Haan ya nahi?",
        "hi": "{spoken} नाम का कोई खाता नहीं मिला। नया खाता बनाऊं? हां या नहीं?",
        "en": "No account found for {spoken}. Should I open a new account? Yes or no?",
    },
    "ask_amount_credit": {
        "hinglish": "{name} ke khaate mein kitne rupaye likhun?",
        "hi": "{name} के खाते में कितने रुपये लिखूं?",
        "en": "How much should I add to {name}'s account?",
    },
    "ask_amount_payment": {
        "hinglish": "{name} ne kitne rupaye jama kiye?",
        "hi": "{name} ने कितने रुपये जमा किए?",
        "en": "How much did {name} pay?",
    },
    "confirm_high_value": {
        "hinglish": "{amount} badi rakam hai. {name} ke khaate mein likhun? Haan ya nahi?",
        "hi": "{amount} बड़ी रकम है। {name} के खाते में लिखूं? हां या नहीं?",
        "en": "{amount} is a large amount. Add it to {name}'s account? Yes or no?",
    },
    "cancelled": {
        "hinglish": "Theek hai, entry nahi likhi.",
        "hi": "ठीक है, एंट्री नहीं लिखी।",
        "en": "Okay, I did not add the entry.",
    },
    "balance": {
        "hinglish": "{name} ka kul baaki {balance} hai.",
        "hi": "{name} का कुल बाकी {balance} है।",
        "en": "{name} owes {balance} in total.",
    },
    "customer_not_found": {
        "hinglish": "{spoken} naam ka koi khata nahi mila.",
        "hi": "{spoken} नाम का कोई खाता नहीं मिला।",
        "en": "No account found for {spoken}.",
    },
    "undone": {
        "hinglish": "Pichli entry hata di. {name} ka baaki ab {balance} hai.",
        "hi": "पिछली एंट्री हटा दी। {name} का बाकी अब {balance} है।",
        "en": "Removed the last entry. {name} now owes {balance}.",
    },
    "nothing_to_undo": {
        "hinglish": "Hatane ke liye koi nayi entry nahi hai.",
        "hi": "हटाने के लिए कोई नई एंट्री नहीं है।",
        "en": "There is no recent entry to remove.",
    },
    "follow_up_cancelled": {
        "hinglish": "Theek hai, woh entry radd kar di.",
        "hi": "ठीक है, वो एंट्री रद्द कर दी।",
        "en": "Okay, that entry is cancelled.",
    },
    "bad_amounts": {
        "hinglish": "Rakam samajh nahi aayi, kripya dobara boliye.",
        "hi": "रकम समझ नहीं आई, कृपया दोबारा बोलिए।",
        "en": "I didn't get the amount. Please say it again.",
    },
    "receipt_credit": {
        "hinglish": "Namaste {name}\n{date} ko aapke khaate mein udhaar likha gaya:\n{items}Kul udhaar: {credit}\nKul baaki: {balance}\n- Bol-Khata",
        "hi": "नमस्ते {name}\n{date} को आपके खाते में उधार लिखा गया:\n{items}कुल उधार: {credit}\nकुल बाकी: {balance}\n- बोल-खाता",
        "en": "Hello {name}\nOn {date}, credit added to your account:\n{items}Credit: {credit}\nTotal due: {balance}\n- Bol-Khata",
    },
    "receipt_mixed": {
        "hinglish": "Namaste {name}\n{date} ki kharidari:\n{items}Kul bill: {total}\nNakad mile: {cash}\nUdhaar likha: {credit}\nKul baaki: {balance}\n- Bol-Khata",
        "hi": "नमस्ते {name}\n{date} की खरीदारी:\n{items}कुल बिल: {total}\nनकद मिले: {cash}\nउधार लिखा: {credit}\nकुल बाकी: {balance}\n- बोल-खाता",
        "en": "Hello {name}\nYour purchase on {date}:\n{items}Bill: {total}\nPaid in cash: {cash}\nOn credit: {credit}\nTotal due: {balance}\n- Bol-Khata",
    },
    "receipt_payment": {
        "hinglish": "Namaste {name}\n{date} ko aapke {cash} jama hue.\nAb baaki: {balance}\nDhanyavaad! - Bol-Khata",
        "hi": "नमस्ते {name}\n{date} को आपके {cash} जमा हुए।\nअब बाकी: {balance}\nधन्यवाद! - बोल-खाता",
        "en": "Hello {name}\nOn {date}, we received {cash} from you.\nRemaining due: {balance}\nThank you! - Bol-Khata",
    },
    "amount_mismatch": {
        "hinglish": "Saamaan ka jod {item_sum} hai, par aapne {spoken} bola. Kaun sa sahi hai, {item_sum} ya {spoken}?",
        "hi": "सामान का जोड़ {item_sum} है, पर आपने {spoken} बोला। कौन सा सही है, {item_sum} या {spoken}?",
        "en": "The items add up to {item_sum}, but you said {spoken}. Which is right, {item_sum} or {spoken}?",
    },
    "reminder": {
        "hinglish": "Namaste {name}. Aapke khaate mein {balance} baaki hai. Suvidha anusaar chuka dijiye. Dhanyavaad! - Bol-Khata",
        "hi": "नमस्ते {name}। आपके खाते में {balance} बाकी है। सुविधा अनुसार चुका दीजिए। धन्यवाद! - बोल-खाता",
        "en": "Hello {name}. {balance} is due on your account. Please pay when convenient. Thank you! - Bol-Khata",
    },
    "edited": {
        "hinglish": "Entry badal di. {name} ka baaki ab {balance} hai.",
        "hi": "एंट्री बदल दी। {name} का बाकी अब {balance} है।",
        "en": "Entry updated. {name} now owes {balance}.",
    },
    "deleted": {
        "hinglish": "Entry hata di. {name} ka baaki ab {balance} hai.",
        "hi": "एंट्री हटा दी। {name} का बाकी अब {balance} है।",
        "en": "Entry deleted. {name} now owes {balance}.",
    },
    "not_editable": {
        "hinglish": "Yeh entry badli nahi ja sakti.",
        "hi": "यह एंट्री बदली नहीं जा सकती।",
        "en": "This entry can't be changed.",
    },
    "service_down": {
        "hinglish": "Abhi awaaz samajhne ki seva band hai. Thodi der baad koshish kijiye.",
        "hi": "अभी आवाज़ समझने की सेवा बंद है। थोड़ी देर बाद कोशिश कीजिए।",
        "en": "The voice service is unavailable right now. Please try again in a little while.",
    },
    "key_missing": {
        "hinglish": "Awaaz ki chaabi (GEMINI_API_KEY) set nahi hai. Abhi haath se entry kijiye.",
        "hi": "आवाज़ की चाबी (GEMINI_API_KEY) सेट नहीं है। अभी हाथ से एंट्री कीजिए।",
        "en": "Voice key not set (GEMINI_API_KEY). You can still add entries by hand.",
    },
    "or": {
        "hinglish": " ya ",
        "hi": " या ",
        "en": " or ",
    },
    "yes": {
        "hinglish": "Haan",
        "hi": "हां",
        "en": "Yes",
    },
    "no": {
        "hinglish": "Nahi",
        "hi": "नहीं",
        "en": "No",
    },
    "customer_created": {
        "hinglish": "{name} ka khata khul gaya.",
        "hi": "{name} का खाता खुल गया।",
        "en": "{name}'s account is open.",
    },
    "customer_updated": {
        "hinglish": "{name} ki jaankari badal di.",
        "hi": "{name} की जानकारी बदल दी।",
        "en": "{name}'s details are updated.",
    },
    "customer_similar": {
        "hinglish": "{options} pehle se hai. Kya yeh wahi customer hai?",
        "hi": "{options} पहले से है। क्या यह वही ग्राहक है?",
        "en": "{options} already exists. Is this the same customer?",
    },
    "phone_taken": {
        "hinglish": "Yeh number {options} ke naam pe hai.",
        "hi": "यह नंबर {options} के नाम पर है।",
        "en": "This number is already saved for {options}.",
    },
    "confirm_opening": {
        "hinglish": "{amount} purana baaki badi rakam hai. Pakka likhun?",
        "hi": "{amount} पुराना बाकी बड़ी रकम है। पक्का लिखूं?",
        "en": "{amount} opening due is a large amount. Are you sure?",
    },
    "add_ask_name": {
        "hinglish": "Naye customer ka naam kya hai?",
        "hi": "नए ग्राहक का नाम क्या है?",
        "en": "What is the new customer's name?",
    },
    "add_bad_phone": {
        "hinglish": "Number poora nahi aaya. 10 ank ka number dobara boliye.",
        "hi": "नंबर पूरा नहीं आया। 10 अंकों का नंबर दोबारा बोलिए।",
        "en": "I didn't get the full number. Please say the 10-digit number again.",
    },
    "add_phone_part": {
        "hinglish": "number {digits}",
        "hi": "नंबर {digits}",
        "en": "number {digits}",
    },
    "add_no_phone": {
        "hinglish": "bina number",
        "hi": "बिना नंबर",
        "en": "no phone number",
    },
    "add_opening_part": {
        "hinglish": "purana baaki {amount}",
        "hi": "पुराना बाकी {amount}",
        "en": "opening due {amount}",
    },
    "add_confirm": {
        "hinglish": "Naya khata: {details}. Sahi hai? Haan ya nahi?",
        "hi": "नया खाता: {details}। सही है? हां या नहीं?",
        "en": "New account: {details}. Is that right? Yes or no?",
    },
    "add_similar": {
        "hinglish": "{options} pehle se hai. Phir bhi naya khata kholun: {details}? Haan ya nahi?",
        "hi": "{options} पहले से है। फिर भी नया खाता खोलूं: {details}? हां या नहीं?",
        "en": "{options} already exists. Open a new account anyway: {details}? Yes or no?",
    },
    "add_phone_taken": {
        "hinglish": "Yeh number {options} ke naam pe hai. Phir bhi naya khata kholun: {details}? Haan ya nahi?",
        "hi": "यह नंबर {options} के नाम पर है। फिर भी नया खाता खोलूं: {details}? हां या नहीं?",
        "en": "This number is saved for {options}. Open a new account anyway: {details}? Yes or no?",
    },
    "add_cancelled": {
        "hinglish": "Theek hai, khata nahi khola.",
        "hi": "ठीक है, खाता नहीं खोला।",
        "en": "Okay, I didn't open the account.",
    },
    "language_changed": {
        "hinglish": "Bhasha Hinglish kar di.",
        "hi": "भाषा हिन्दी कर दी गई।",
        "en": "Language set to English.",
    },
}

def rupees(amount: int) -> str:
    """Format rupees with Indian digit grouping: 1234567 -> ₹12,34,567."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    return f"{sign}₹{digits}"


def say(key: str, script: Language, **values: object) -> str:
    formatted = {k: rupees(v) if isinstance(v, int) and not isinstance(v, bool) else v for k, v in values.items()}
    return TEMPLATES[key][script].format(**formatted)


def unclear(script: Language) -> str:
    return UNCLEAR_REPLY[script]


def options(names: list[str], script: Language) -> str:
    return TEMPLATES["or"][script].join(names)


def saved_reply(entry_type: str, script: Language, *, name: str, credit: int, cash: int, balance: int) -> str:
    """Spoken after a save: only what was added/received, never the total balance."""
    if entry_type == "payment":
        return say("saved_payment", script, name=name, cash=cash, balance=balance)
    if entry_type == "mixed":
        return say("saved_mixed", script, name=name, total=credit + cash, cash=cash, credit=credit, balance=balance)
    return say("saved_credit", script, name=name, credit=credit, balance=balance)


def new_account_details(language: Language, *, name: str, phone: str | None, opening: int) -> str:
    """'Mohan, number 9 8 7 6 5 4 3 2 1 0, purana baaki ₹500' — digits spaced so they are read one by one."""
    parts = [name]
    parts.append(say("add_phone_part", language, digits=" ".join(phone)) if phone else say("add_no_phone", language))
    if opening > 0:
        parts.append(say("add_opening_part", language, amount=opening))
    return ", ".join(parts)


def whatsapp_url(phone: str | None, text: str) -> str | None:
    """wa.me link with the message pre-filled; Indian numbers get the 91 prefix."""
    if not phone:
        return None
    from urllib.parse import quote

    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(text)}"


def date_label(moment: datetime) -> str:
    """'28 Nov 2026' in India time."""
    local = moment.astimezone(IST)
    return f"{local.day} {local.strftime('%b %Y')}"


def _quantity(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def item_label(item: dict[str, Any]) -> str:
    """'Chini 1 kg – ₹50', 'Sarson tel 1 L', or just 'Doodh'."""
    name = str(item.get("name") or "").strip()
    label = name[:1].upper() + name[1:]
    if item.get("quantity"):
        unit = UNIT_LABELS.get(item.get("unit") or "", item.get("unit") or "")
        label += f" {_quantity(item['quantity'])}" + (f" {unit}" if unit else "")
    if item.get("amount") is not None:
        label += f" – {rupees(int(item['amount']))}"
    return label


def whatsapp_receipt(
    entry_type: str,
    script: Language,
    *,
    name: str,
    credit: int,
    cash: int,
    balance: int,
    items: list[dict[str, Any]],
    date: str,
) -> str:
    """The dated confirmation the customer receives after a saved entry."""
    items_text = "".join(f"• {item_label(item)}\n" for item in items)
    if entry_type == "payment":
        return say("receipt_payment", script, name=name, date=date, cash=cash, balance=balance)
    if entry_type == "mixed":
        return say(
            "receipt_mixed", script, name=name, date=date, items=items_text,
            total=credit + cash, cash=cash, credit=credit, balance=balance,
        )
    return say("receipt_credit", script, name=name, date=date, items=items_text, credit=credit, balance=balance)
