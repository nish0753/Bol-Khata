# Code Standards

## Commands

| Task          | Command |
| ------------- | ------- |
| Install (backend)  | `cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt` |
| Install (frontend) | `cd frontend && npm install` |
| Run backend   | `cd backend && source .venv/bin/activate && uvicorn main:app --reload --port 8000` |
| Run frontend  | `cd frontend && npm run dev` (Vite on http://localhost:5173) |
| Test (all)    | `cd backend && pytest` |
| Test (one)    | `cd backend && .venv/bin/pytest tests/test_parser.py::test_valid_output_parses` |
| Test (live AI) | `cd backend && RUN_LIVE=1 .venv/bin/pytest -m live -v` (needs `GEMINI_API_KEY`) |
| Lint / format | `cd frontend && npm run lint` (oxlint); backend: none configured |
| Build         | `cd frontend && npm run build` |
| Production image (local) | `docker compose up --build` → http://localhost:8080 |
| Deploy (Cloud Run) | `PROJECT_ID=<id> ./deploy/deploy-cloud-run.sh` (see `docs/deploy.md`) |
| Reset data    | Delete `backend/Bol-Khata.db` and restart the backend (it reseeds) |

## General

- Keep each backend file to its boundary from `architecture.md`: routes in
  `main.py`, rules in `ledger.py`, wording in `replies.py`, SQL in
  `database.py` and AI in `parser.py`.
- Every user-facing sentence exists in every app language. Spoken and
  WhatsApp text lives in `backend/replies.py` `TEMPLATES`, and UI text in
  `frontend/src/lib/i18n.ts`. Never hard-code UI text in components; use
  `useT()`. Replies stay short enough to speak in a few seconds. Keep reply and confirmation templates in one
  place, so the script can be changed and dialects added later.
- Fix root causes in the prompt or the rules. Do not add one-off string hacks
  for specific test phrases.

## Python

- Use type hints on all functions. Use Pydantic models for every request,
  response and parser result.
- Read configuration (API keys, model names, confidence threshold) from
  environment variables with documented defaults in `.env.example`.
- Store money as `int` rupees. Never use floats for amounts.

## FastAPI

- All routes live under `/api`.
- CORS allows the Vite dev origin (`http://localhost:5173`). Make the origin
  configurable through an environment variable.
- `POST /api/voice-command` accepts `multipart/form-data` with either an
  `audio` file or a `text` field.

## Interfaces (API / CLI / jobs)

- `GET /api/dashboard` returns:
  - `server_time`, `today {credit, cash}` and `total_pending` (the sum of
    positive balances).
  - `customers[]`, highest balance first: `id, name, phone, balance,
    last_activity, reminder_text, reminder_url`.
  - `recent_transactions[]`, newest first, with statuses saved, info and
    undone: `id, customer_id, customer_name, type, status, credit_amount,
    cash_amount, items, transcript, created_at, updated_at, balance_after,
    receipt, receipt_url, editable, can_undo, undo_expires_at`.
  - `latest_confirmation {transaction_id, customer_name, text,
    whatsapp_url}`.
  - `open_follow_up {transaction_id, status, question, suggestions}`.
  - There is no daily summary.
- `POST /api/voice-command` takes multipart `audio` (file, up to 10 MB) or
  `text` (form field), exactly one.
- `POST /api/undo-last` takes no body.
- `GET /api/customers/{id}` returns the profile:
  - `customer {id, name, phone, aliases, balance, reminder_text,
    reminder_url}`.
  - `stats {total_credit, total_paid, entries, first_entry_at,
    last_entry_at}`.
  - `days[]`, newest first: `{date, label, credit, cash, entries[] {id,
    type, time, created_at, items, credit_amount, cash_amount,
    balance_after, transcript, receipt, receipt_url, edited}}`.
  - It includes saved ledger entries only, and returns 404 for an unknown
    id.
- `POST /api/transactions` adds a manual entry. It takes JSON
  `{customer_id, type: credit|payment|mixed, credit_amount, cash_amount,
  items[], confirmed}`.
  - Above ₹10,000 without `confirmed: true` it returns 409 with `status:
    needs_confirmation`.
  - Empty amounts return 409 `not_editable`, and an unknown customer
    returns 404.
  - Saved entries get the same receipt and balance rules as voice, plus
    `details.source = "manual"`.
- `POST /api/customers` takes JSON `{name, phone?, aliases[], opening_balance,
  force, confirmed}` and opens a khata.
  - It returns 409 `similar` (with `similar[]` names) when the name or
    phone matches an existing customer, unless `force: true`.
  - It returns 409 `needs_confirmation` for an opening due above ₹10,000
    without `confirmed: true`.
  - It returns 422 for a blank name or a non-mobile phone; phones are
    normalized from +91 or a leading 0 to 10 digits.
- `PATCH /api/customers/{id}` takes `{name?, phone?, aliases?, force}`.
  Sending `phone: null` clears the phone. It returns 409 `similar` for a
  rename onto an existing name or a phone already in use, and 404 for an
  unknown id. It never changes the balance.
- `GET /api/settings` returns `{language, languages[]}`. `PUT /api/settings`
  takes `{language}` (422 if unknown) and returns the command shape, with
  the reply in the new language.
- The dashboard includes `language {code, options[]}` and `voice_ready`
  (false when the AI key is not set; the soundbox then shows "key not set").
- The app starts without any keys or `.env`. A missing key makes
  `voice-command` return 503 with the `key_missing` reply, never a crash.
- `POST /api/tts` takes `{text}` (up to 300 characters) and returns MP3, or
  503 to fall back to the browser voice. `GET /api/tts/usage` returns the
  characters used against the budget.
- `PATCH /api/transactions/{id}` takes JSON `{credit_amount?, cash_amount?,
  delete?}`. It returns 404 for an unknown id, 422 for an empty or negative
  body, and 409 for an entry that isn't a saved ledger entry.
- Every mutating endpoint returns `{status, reply, suggestions,
  transaction_id, changed_customer_id, change, transcript, intent,
  confidence, dashboard}`, so the frontend can always re-render from one
  response.
- When the AI provider is unavailable, `voice-command` returns 503 with the
  same shape, `status: "error"` and a Hindi reply.
- `change` is `credit` (flash red: the balance went up) or `payment` (flash
  green: the balance went down).
- The LLM's JSON is validated before any rule runs. Validation failure counts
  as low confidence.

## Data and Storage

- Every SQL statement lives in `database.py` and uses parameters (never
  string formatting).
- Balance changes and status changes happen in one SQLite transaction.
- Aliases and items are stored as JSON-encoded TEXT.

## Testing

- Backend tests run offline. Mock the parser's LLM call, and test the rules
  in `ledger.py` against parse results, with a fixed `now`.
- Tests that call real Gemini, OpenAI or Wispr Flow use `@pytest.mark.live` and are
  skipped unless `RUN_LIVE=1` is set.
- The fixture set in `backend/tests/fixtures/voice_commands.json` is the
  acceptance test for parser quality (see `project-overview.md`).
- Each test uses a temporary SQLite file, never `Bol-Khata.db`.
  `tests/conftest.py` isolates every test from `backend/.env` and removes
  `SARVAM_API_KEY`. Never let a test spend Sarvam credits.

## Styling

- Use the tokens and Tailwind theme defined in `ui-context.md`. Do not
  hardcode hex values in components.
- Generate sounds with the Web Audio API (oscillators). Do not add audio
  asset files.

## File Organization

- `backend/`: `main.py`, `database.py`, `parser.py`, `requirements.txt`,
  `.env.example`, `tests/`.
- `frontend/src/components/soundbox/`: push-to-talk, waveform, status pill,
  quiet toggle, demo drawer, suggestion chips.
- `frontend/src/components/dashboard/`: summary cards, ledger table, feed,
  WhatsApp receipts.
- `frontend/src/lib/`: `api.ts` (the only place that calls `fetch`),
  `recorder.ts`, `sounds.ts`, `speech.ts` and `storage.ts`.
- Constants shared between components go in their own `.ts` files (oxlint
  `only-export-components`).
- `docs/context/`: these spec documents.
