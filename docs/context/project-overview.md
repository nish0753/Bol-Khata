# Bol-Khata

## Overview

Bol-Khata ("speaking ledger") is a voice-first digital khata for kirana
shopkeepers in Bihar, who mostly speak Hindi. The shopkeeper presses one
button on a countertop "soundbox" and speaks a Hindi command such as "Ramesh
chacha ko 150 ka cheeni aur tel udhaar likh do". An AI agent turns that speech
into a structured ledger entry. The app matches it to the right customer,
updates their balance and speaks a short Hindi confirmation back. Every saved
entry also produces a WhatsApp confirmation message for the customer, so the
customer can see that exactly the amount they bought was recorded and nothing
more. It replaces the paper udhaar notebook without making the shopkeeper
type. It is built as a demo web app that judges can try with a microphone or
with sample phrases. Bhojpuri, Magahi and other Bihari languages are a later
phase.

## Goals

1. Turn a spoken Hindi or Hinglish ledger command into a correct saved entry,
   with a spoken reply, in one press-and-speak interaction.
2. Never save a wrong entry silently. Ambiguous names, missing amounts,
   unclear audio and amounts above ₹10,000 always trigger a follow-up
   question instead of a save.
3. Pass all six live test commands in "Success Criteria" end to end.
4. Make every mistake recoverable: undo by voice or button within 30 seconds,
   and manual edit or delete from the dashboard.

## Core Flow

1. The shopkeeper opens the app. The left panel is the soundbox and the right
   panel is the dashboard. State loads from the backend, including any open
   follow-up question.
2. The shopkeeper holds or taps the push-to-talk button. A start beep plays,
   the button pulses red and a live waveform shows while recording.
3. Recordings shorter than 0.6 seconds are discarded. Otherwise the audio (or
   demo text) is sent to `POST /api/voice-command`.
4. The backend transcribes the audio and the parser returns strict JSON with
   intent, customer name, amounts, items, confidence and a Hindi reply.
5. The backend fuzzy-matches the customer and applies the safety rules. Then
   it either saves the entry and updates the balance, or stores an open
   follow-up (clarify, missing amount, or high-value confirmation) without
   touching any balance.
6. The response carries the updated dashboard and the reply. The soundbox
   speaks the reply (or only beeps in quiet mode), plays the success or error
   sound, and shows any suggestion chips. After a clarify question it reopens
   the microphone for 6 seconds.
7. The dashboard refreshes. The affected customer row flashes red (credit) or
   green (payment), a feed item appears with its undo and edit buttons, and a
   simulated WhatsApp receipt bubble is added.

## Features

### Voice capture (soundbox, left panel)

- Oversized round push-to-talk button: green when idle, pulsing red while
  listening, amber while processing or when clarification is needed.
- Status pill showing Ready, Listening, Processing or Needs clarification.
- Live audio waveform while recording, using the browser microphone.
- Web Audio API sounds: a crisp beep on record start, a happy double chime on
  save, and a soft low tone on error.
- Automatic Indian Hindi text-to-speech of the backend reply, with the reply
  text shown in bold on the soundbox.
- Quiet mode toggle that mutes the spoken balance announcement (for privacy in
  front of other shoppers) and plays only a soft confirmation beep.
- Collapsible demo drawer with 5 clickable sample phrases, so the app can be
  tested without a microphone.
- Taps shorter than 0.6 seconds are ignored.
- Suggestion chips for clarify questions (for example, "Raju Verma" and "Raju
  Kumar"). The microphone reopens automatically for 6 seconds.

### Voice-to-JSON agent (backend parser)

- Accepts audio or text and returns strict JSON with `intent`,
  `customer_name`, `credit_amount`, `cash_amount`, `items`, `confidence` and
  `reply`. Hindi as spoken in Bihar is the primary input language, and
  Hinglish is tolerated. The reply is natural, simple Hindi (the script is
  an open question).
- Gemini (free tier) takes the audio directly and returns the JSON in one
  call. OpenAI or Wispr Flow can be switched in for speech-to-text later.
- The prompt is structured so that regional vocabulary (Bhojpuri and Magahi
  number words and retail terms) can be added later without a rewrite.
- Six intents: `credit`, `payment`, `mixed`, `balance_check`, `undo`,
  `clarify`.
- Understands spoken Indian numbers: dedh sau = 150, sawa sau = 125, dhai sau
  = 250, paune do sau = 175, and similar forms.
- Understands retail words: udhaar, baaki and likh do mean credit; jama and
  wapas mean payment received.
- Mixed entries are calculated automatically: a ₹200 total with ₹50 cash and
  the rest on credit gives cash = 50 and credit = 150.

### Ledger rules (backend)

- Customer names are fuzzy-matched against names and aliases before any new
  account is created. If a name matches an existing customer, no new
  customer is created.
- If a name matches no one, nothing is saved. The soundbox first asks
  whether to open a new khata ("naya khata banaun?"). The customer is
  created and the entry saved only after a "haan".
- When several customers match closely (for example, "Raju" matches Raju
  Verma and Raju Kumar), nothing is saved and the backend asks which one is
  meant.
- When the amount is missing, the entry is stored with status pending and
  the reply asks how many rupees to add.
- When any amount is above ₹10,000, the entry needs a spoken yes or no before
  it is saved.
- When confidence is below 0.7 or the audio is unclear, nothing is saved and
  the reply is "awaaz saaf nahi aayi, kripya dobara boliye."
- Undo reverses the most recent saved entry if it was saved within the last
  30 seconds. Saying "galat ho gaya, pichla hatao" triggers it by voice.
- Any entry can be edited (amount) or deleted manually from the dashboard,
  and the balance is recalculated.

### Companion dashboard (right panel)

- Three summary cards: Today's udhaar (red), Today's cash / jama (green) and
  Total pending balance (blue).
- Searchable customer ledger table with name, phone, pending balance, last
  activity time and a green WhatsApp reminder button.
- The WhatsApp reminder opens a pre-filled `wa.me` link with a polite Hindi
  message that includes the exact pending balance.
- A row flashes red on new credit and green on payment received.
- Two tabs at the bottom:
  - **Live transaction feed**: each spoken transcript, how long ago it was
    spoken, a 30-second undo button and an edit button. Balance checks also
    appear here, as read-only items without undo or edit.
  - **WhatsApp confirmations**: green chat bubbles showing the confirmation
    message each customer receives after every saved entry. Each message
    states the items, the exact amount recorded (credit and/or cash) and the
    new balance, for example "Aapke khaate mein ₹50 ka saaman udhaar likha
    gaya. Kul baaki: ₹350."
- Only per-entry confirmations go to customers. There are no daily summaries
  for customers.
- All state survives a page reload.

### Customers and language

- **Naya customer** (a button on the Khata screen) opens a form with name,
  optional 10-digit mobile, nicknames (comma-separated) and an optional
  opening due.
  - It warns before creating when the name is close to an existing
    customer, or the phone is already saved. The shopkeeper can still
    continue, because family members may share a phone.
  - An opening due above ₹10,000 asks "pakka?" first.
  - The opening due is saved as a first "purana baaki" entry, so the
    balance is always explained by entries.
- **New customer by voice**: "Naya customer Mohan, number 98765 43210,
  purana baaki 500" (or in English, "New customer…").
  - Nothing is created straight away. The soundbox reads everything back,
    with the number digit by digit ("…number 9 8 7 6 5 4 3 2 1 0, purana
    baaki ₹500. Sahi hai? Haan ya nahi?"), and creates the khata only on
    haan.
  - If the name is missing, it asks for it. If the number is incomplete,
    it asks for the 10 digits again.
  - A similar name or a known number is mentioned in the question.
- **Edit details** (the icon in the profile's top bar) changes the name,
  phone and nicknames. It never changes the balance.
- **App language** (the 文A icon in the top bar): हिन्दी, Hinglish (Roman) or
  English (India).
  - It changes the screens, spoken replies, the Sarvam/browser voice,
    WhatsApp messages and the demo phrases.
  - It is stored on the backend and survives a reload.
  - Adding another language (such as Kannada) means one translation column
    in the frontend and backend plus one language entry.

### Manual control

- In a customer's profile, the **Udhaar likho** (red) and **Jama karo**
  (green) buttons open a big phone-style number keypad with an optional
  item note. They save an entry without voice, using the same receipt,
  flash and sound as a voice entry.
- Above ₹10,000, the keypad asks "pakka?" with Haan / Nahi before saving.
- Every saved entry can be edited (amount) or deleted from the live feed
  and from the profile, and the balance is recalculated.

### Itemized entries and customer profile

- Each item is stored with its name, quantity, unit and amount. For example,
  "1 kilo chini 50 ka aur 1 litre sarson tel 180 ka" becomes Chini 1 kg ₹50
  and Sarson tel 1 L ₹180, total ₹230.
- An item's amount is saved only when its price is spoken. With only a total
  spoken, the total is saved and items keep their name and quantity.
- If every item has a price and a different total is spoken, nothing is
  saved. The soundbox asks which amount is right and shows both as chips.
- WhatsApp confirmations are dated and itemized. For example: "28 Nov 2026
  ko aapke khaate mein udhaar likha gaya: • Chini 1 kg – ₹50 • … Kul udhaar
  ₹230, Kul baaki ₹680".
- Clicking a customer opens their profile panel:
  - A header with the pending balance, WhatsApp reminder, total udhaar,
    total jama and entry count.
  - The history grouped by date, newest first, with day totals.
  - Entry cards showing the time, type, an item table (item, qty, amount),
    the balance after and a receipt link.
  - It updates live as new entries are saved.
- Spoken save replies state only what was added or received ("Sharma Ji ke
  khaate mein ₹230 udhaar likh diya."), never the total balance. Balance
  checks still speak the balance, and WhatsApp confirmations still show
  it.

## Scope

### In Scope

- Single shop, single shopkeeper, local demo deployment.
- FastAPI backend with a local SQLite database (`Bol-Khata.db`) seeded with 5
  sample customers.
- React + Vite + Tailwind frontend with the split soundbox and dashboard
  layout.
- Hindi voice and text input (Bihar usage first, Hinglish tolerated), with
  Hindi replies.
- Gemini for speech-to-text and parsing, with OpenAI and Wispr Flow as
  optional switches.
- The REST endpoints `GET /api/dashboard`, `POST /api/voice-command`,
  `POST /api/undo-last` and `PATCH /api/transactions/{id}`.
- Simulated WhatsApp receipts, and real `wa.me` reminder links that the
  shopkeeper sends manually.

### Out of Scope

- User accounts, login, multiple shops or multi-device sync.
- Sending WhatsApp or SMS messages automatically (receipts are simulated
  only).
- Payments, UPI integration, inventory or GST invoicing.
- Native mobile apps (the "companion app" is a panel inside the web page).
- Production hosting, backups and data migration.
- Bhojpuri, Magahi and other Bihari languages. These are a planned later
  phase.
- Daily or periodic summaries sent to customers.
- A message queue (RabbitMQ). It isn't needed for synchronous single-shop
  use; add it only if a later requirement calls for it.

## Success Criteria

Each of these, spoken live (or clicked in the demo drawer), produces the
stated result end to end:

1. "Ramesh chacha ko 150 ka cheeni aur tel udhaar likh do." Saves a credit of
   ₹150 with items cheeni and tel. Ramesh's balance goes from ₹300 to ₹450,
   the row flashes red and a WhatsApp confirmation bubble appears stating
   ₹150 and the new balance of ₹450.
2. "Suresh 200 ka samaan liya, 50 cash diya, baaki udhaar." Saves a mixed
   entry with cash ₹50 and credit ₹150. Suresh's balance goes up by ₹150.
3. "Raju ko 80 ka doodh udhaar likh do." Nothing is saved. The soundbox turns
   amber, asks which Raju, shows Raju Verma and Raju Kumar chips and reopens
   the mic. Answering "Raju Verma" saves ₹80 credit to Raju Verma only.
4. "Sharma ji ka kitna baaki hai?" Speaks Sharma Ji's current balance (₹450
   from the seed data) and changes no balance. It appears in the feed as a
   read-only item, and stays silent apart from a beep in quiet mode.
5. "Galat ho gaya, pichla hatao." Spoken within 30 seconds of a saved entry,
   it removes that entry, restores the previous balance and says the last
   entry was removed.
6. "Ramesh chacha ne 100 jama kar diye." Saves a ₹100 payment and reduces
   Ramesh's balance by ₹100. The row flashes green.
7. Reloading the page at any point, including mid-clarification, shows the
   same balances, feed and open question.
8. A command for a name that matches no customer (for example, "Mohan ko 60
   ka udhaar") saves nothing until the shopkeeper says "haan" to "naya khata
   banaun?".

## Quality and Evaluation

- **Answer key / test set**: `backend/tests/fixtures/voice_commands.json`
  holds the six success-criteria commands plus number-word cases (dedh sau,
  sawa sau, dhai sau, paune do sau), alias cases (chacha, Sharma ji) and
  noise or low-confidence cases. It also includes Hindi phrasings typical of
  Bihar and unknown-name cases. Each case lists the expected intent,
  customer, amounts and resulting status.
- **Metrics**: intent accuracy, exact-match on amounts, correct customer
  resolution (including "clarify" for ambiguous names) and zero unsafe saves
  (an entry saved when the rules require a follow-up).
- **Targets**: 100% on the six success-criteria commands, 0 unsafe saves, and
  at least 90% exact-match on the remaining fixture cases.
