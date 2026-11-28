# Architecture Context

## Stack

| Layer               | Technology                                   | Role |
| ------------------- | -------------------------------------------- | ---- |
| Language / runtime  | Python 3.11+ (backend), TypeScript in the browser (frontend) | Backend logic and the UI |
| Framework           | FastAPI + uvicorn                            | REST API, CORS, request validation with Pydantic |
| Data / storage      | SQLite (`backend/Bol-Khata.db`) via `sqlite3` | Customers, transactions and open follow-ups |
| AI (default)        | Google Gemini via `google-genai`, free tier from Google AI Studio (`GEMINI_API_KEY`) | One call takes the audio (or text) and returns the strict JSON parse |
| AI (optional)       | OpenAI (`OPENAI_API_KEY`), Wispr Flow (`WISPR_API_KEY`) | Alternative speech-to-text providers chosen with `STT_PROVIDER`; off by default |
| Text-to-speech      | Sarvam Bulbul (`bulbul:v4-flash`, `SARVAM_API_KEY`) through `POST /api/tts`, with the browser SpeechSynthesis as fallback | Natural Indian Hindi voice for spoken replies |
| Fuzzy matching      | `rapidfuzz`                                  | Matching spoken names to customer names and aliases |
| UI                  | React + Vite + Tailwind CSS                   | Soundbox panel and companion dashboard |
| Browser APIs        | MediaRecorder, Web Audio API, SpeechSynthesis | Recording, waveform and sounds, Hindi TTS |

Besides the packages named in the brief, `requirements.txt` also lists
`python-multipart` (audio uploads), `python-dotenv` (loading `.env`) and
`rapidfuzz`. RabbitMQ is not used: every command is processed synchronously
in the request. Gemini is the default because it is free for a demo, handles
Indian speech well, and does transcription and parsing in one call. The
model name comes from `GEMINI_MODEL` (default `gemini-3.5-flash-lite`),
with `GEMINI_FALLBACK_MODELS` tried in order when a model is retired,
overloaded or rate-limited, and `GEMINI_THINKING_LEVEL=minimal` for speed. When `STT_PROVIDER` is
`openai` or `wispr`, that provider transcribes the audio first and Gemini
parses the transcript. The Wispr integration is built once API access is
available.

## System Boundaries

- `backend/main.py`: the FastAPI app, CORS middleware and route handlers
  only. It wires the parser to the ledger and returns responses.
- `backend/ledger.py`: the ledger rules (fuzzy name match, ambiguity,
  unknown-name confirmation, pending amount, high-value confirmation, low
  confidence, mixed-math recheck, follow-up resolution, undo window, and
  edit and delete from unit 5). This is the only module that decides
  whether an entry is saved or a balance changes. It also builds the
  parser context.
- `backend/dashboard.py`: builds the read-only dashboard payload (totals,
  customers with WhatsApp reminder links, feed with receipts and undo
  state, the latest confirmation and the open follow-up). It never writes.
- `backend/tts.py`: Sarvam text-to-speech. It keeps a disk cache in
  `backend/tts_cache/` (gitignored), one MP3 per unique sentence, and a
  character budget (`SARVAM_CHAR_BUDGET`, with usage in
  `tts_cache/usage.json`). Any failure raises `TTSUnavailable`, and the
  endpoint then returns 503, which tells the browser to use its own voice.
- `backend/replies.py`: every user-facing sentence (spoken replies and
  WhatsApp confirmations) in Roman and Devanagari, and rupee formatting
  with Indian grouping.
- `backend/database.py`: the SQLite connection, schema creation, seed data
  and all SQL queries, including the dashboard aggregates. No AI calls and no
  business rules.
- `backend/parser.py`: the voice-to-JSON agent. It holds the Gemini call (audio or
  text in, JSON out), the optional OpenAI and Wispr speech-to-text adapters, the prompt (intents, spoken numbers, retail vocabulary, mixed
  math) and strict output validation into a Pydantic model. It has no
  database access and returns a parse result, never a decision to save.
- `backend/tests/`: pytest tests and the voice-command fixture set.
- `frontend/src/`: the React app. Soundbox components own recording, sounds,
  TTS and quiet mode. Dashboard components own cards, the ledger table, the
  feed and receipts. An API client module owns all `fetch` calls. The
  frontend never computes balances; it renders what the backend returns.

## Storage Model

- **SQLite `customers`**: `id`, `name`, `aliases` (JSON-encoded list stored
  as TEXT), `phone` (10-digit Indian mobile), `balance` (current pending
  balance in rupees).
- **SQLite `transactions`**: `id`, `customer_id` (nullable while a follow-up
  is open and the customer is unresolved), `type` (credit, payment, mixed or
  balance_check, or add_customer, which only ever appears as an open
  follow-up for voice onboarding and is closed as cancelled once
  resolved),
  `credit_amount`, `cash_amount`, `items` (JSON list of `{name, quantity,
  unit, amount}` stored as TEXT; older plain-string items are normalized on
  read; `unit` is one of kg, g, l, ml, pc, packet, dozen or null),
  `raw_transcript`, `status`, `created_at`. It also adds `updated_at`, so the
  undo window can be measured from the moment an entry was saved, and
  `details` (JSON TEXT). For an open follow-up, `details` holds the
  question, the spoken name, the candidates, the suggestion chips and the
  amounts as spoken. For a saved entry it holds `balance_after` and the
  WhatsApp `receipt` text. Missing columns are added automatically on
  startup. When the type or status CHECK lists change, the table is
  rebuilt automatically with all rows copied (`database._rebuild_transactions`).
- **Transaction statuses**: `saved` (affects balance), `pending_amount`,
  `needs_clarification`, `needs_confirmation` (these three are open
  follow-ups and never affect balance), `needs_new_customer` (an open
  follow-up waiting for "haan" to create the customer), `info` (a balance
  check, which is shown in the feed and never affects balance), `undone`,
  `deleted`, `cancelled`.
- **WhatsApp confirmation text** is generated by the backend for every
  `saved` entry and returned with the transaction. It states the items, the
  exact credit and/or cash recorded, and the new balance.
- **Open follow-ups live in the database**, not in memory, so a clarify
  question or a pending amount survives a page reload or a backend restart.
- **SQLite `settings`**: key/value app settings. `language` is one of `hi`,
  `hinglish` or `en`. Unset means `APP_LANGUAGE`, or else the legacy
  `REPLY_SCRIPT` (devanagari → hi, roman → hinglish).
- **Browser `localStorage`**: UI preferences only (quiet mode, selected tab,
  demo drawer open or closed). No ledger data.
- **Audio**: not stored. Recordings are processed in memory and discarded;
  only the transcript is kept.

## Auth and Access Model

- No authentication. This is a single-shopkeeper local demo, and the API is
  meant to be reachable from the local frontend origin only, through CORS.

## Deployment

- One container (`Dockerfile`, multi-stage). Node builds `frontend/dist` with
  `VITE_API_URL=""` (same origin). The Python 3.12 slim image runs
  `uvicorn main:app` as a non-root user on `$PORT`.
- `main.py` serves the build with a catch-all route: `/assets/*` gets
  immutable caching, unknown non-`/api` paths get `index.html`, and `/api/*`
  stays a JSON API. Locally, `docker-compose.yml` runs the same image on
  :8080 with a data volume.
- Cloud Run (`deploy/deploy-cloud-run.sh`): `asia-south1`, min = max = 1
  instances (SQLite is a local file), and keys from Secret Manager
  (`gemini-api-key`, `sarvam-api-key`). Other settings are in
  `deploy/cloudrun.env.yaml`. Data and the Sarvam usage counter reset if the
  instance is replaced.

## Security and Data Handling

- Secrets (`GEMINI_API_KEY`, optional `OPENAI_API_KEY` and `WISPR_API_KEY`)
  are read from `backend/.env`, which is gitignored. Only
  `backend/.env.example` with blank values is committed.
- Audio and text are sent to Gemini (or the chosen speech-to-text provider).
  Customer names in the speech leave the machine. Customer names and aliases
  may be sent as matching context, but balances and phone numbers are never
  sent.
- Spoken reply text (which can include customer names and balances) is sent
  to Sarvam for speech. In quiet mode nothing is sent.
- On the Gemini free tier, Google may use the data to improve its products.
  Only fictional seed data is used on the free tier; real customer data
  needs a paid tier.
- Seed customers are fictional. Phone numbers are made-up 10-digit numbers.
- Retention: the SQLite file is kept indefinitely on the local machine.
  Deleting `Bol-Khata.db` resets the app to the seed data.

## Invariants

1. A customer's `balance` changes only when a transaction enters or leaves
   status `saved`. Every save, undo, edit and delete applies exactly the
   matching delta in the same database transaction.
2. Nothing is saved when the name is ambiguous, the name matches no
   customer, the amount is missing, any amount is above ₹10,000 without a
   "yes", or confidence is below 0.7. These cases create or keep an open
   follow-up instead.
3. A new customer is never created when the spoken name fuzzy-matches an
   existing customer, and never without the shopkeeper's "haan".
4. For a mixed entry, `credit_amount + cash_amount` equals the spoken total.
   The backend recomputes this and does not trust the LLM's arithmetic.
5. The parser never touches the database. `ledger.py` is the only place
   that turns a parse result into a ledger change.
6. Parser output is validated against a strict Pydantic schema. Invalid or
   non-JSON output is treated as low confidence, never saved.
7. At most one open follow-up exists at a time. A new unrelated command
   cancels it.
8. Undo only reverses a `saved` entry whose `updated_at` is within the last
   30 seconds.
9. All money is stored as integer rupees.
10. "Today" means the current calendar day in Asia/Kolkata time.
