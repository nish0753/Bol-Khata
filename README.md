# Bol-Khata

A voice-first ledger (khata) for small kirana shops. The shopkeeper says
*"Sharma ji ke khate mein dedh sau likh do"*, and the app writes ₹150 of
credit to Sharma ji's account, speaks a short reply, and gives a WhatsApp
receipt. It is built for Hindi-speaking shopkeepers in Bihar, including
those who can't read, so every action works by voice and the screen uses
big numbers and colours.

## Run it (one command)

```bash
docker compose up --build
```

Open **http://localhost:8080**.

**No keys are needed to start.** The app opens with 5 sample customers. You
can add customers and add, edit or delete entries by hand. Without a key,
voice commands show **"Voice off: GEMINI_API_KEY not set"** and replies use
the browser's own voice.

To turn on voice:

```bash
cp backend/.env.example backend/.env
# set GEMINI_API_KEY=... (free key: https://aistudio.google.com/apikey)
docker compose up --build
```

`SARVAM_API_KEY` is optional. It gives a more natural Hindi voice.

## What it does

- **Voice entries in Hindi, Hinglish or Indian English.** Gemini turns
  speech into structured JSON in one call.
  - **Indian number words:** dedh sau = 150, dhai sau = 250,
    paune do sau = 175.
  - **Shop words:** udhaar / likh do = credit; jama / wapas = payment.
  - **Mixed bills:** "300 ka saman, 100 cash diya" = ₹200 credit.
  - **Items with quantities:** "1 kilo chini 45, 1 litre tel 180".
- **Safe by design.** Nothing is saved when:
  - the name is unclear (two Rajus means it asks "which Raju?");
  - the amount is missing, or above ₹10,000 without a "haan";
  - item prices don't add up to the spoken total;
  - Gemini is less than 70% sure.
- **Follow-up questions by voice.** It asks the question, shows answer
  chips, and reopens the mic for the answer.
- **Undo** by voice ("galat ho gaya") or button within 30 seconds. Entries
  can also be edited or deleted by hand.
- **Add customers by voice** ("naya grahak Sunil, number 98…"), with a
  read-back before saving.
- **A phone-style dashboard:**
  - pending balances and today's totals;
  - a customer profile with day-by-day history;
  - WhatsApp reminders and receipts;
  - a live feed.
- **Fast turn-taking.** The mic stops on its own after about 1.2 seconds of
  silence.

## Tech

| Part | Stack |
|---|---|
| Backend | FastAPI, SQLite, Pydantic, rapidfuzz (name matching) |
| AI | Google Gemini (speech and parsing); Sarvam Bulbul TTS (optional) |
| Frontend | React, Vite, TypeScript, Tailwind; Web Audio for the mic and sounds |
| Deploy | One Docker image: FastAPI serves the built React app on port 8080 |

## Project layout

```
backend/    main.py (routes) · ledger.py (rules, the only writer) · parser.py (Gemini)
            database.py (SQL) · replies.py (all spoken text) · tts.py · tests/
frontend/   src/components/soundbox (mic panel) · src/components/dashboard · src/lib
docs/       context/ (specs: overview, architecture, standards, progress) · deploy.md
```

## Develop without Docker

```bash
# backend (http://localhost:8000)
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# frontend (http://localhost:5173)
cd frontend && npm install && npm run dev
```

Tests run offline and never call Gemini or Sarvam: `cd backend && pytest`.

## Notes

- Data lives in a SQLite file inside the Docker volume `bolkhata-data`.
  Remove the volume to reset to the sample customers.
- Microphone access needs `localhost` or HTTPS.
- `deploy/` has a Google Cloud Run script (see `docs/deploy.md`).
