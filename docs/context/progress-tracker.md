# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- In progress. Units 1 to 8 are done, plus Sarvam TTS and the itemized
  profile. What remains is unit 9 (live browser verification) and the full
  live answer-key run.

## Current Goal

- Hackathon prototype submission (deadline 30 Nov, 11:59 pm): a public
  GitHub repo that starts with `docker compose up` on :8080 with no keys
  and no `.env`. Then collect feedback from friends testing the Cloud Run
  deployment.

- Unit 9: live verification. Speak the step-8 commands in the browser with
  a real mic, and check the layout, flashes, profile, chips, the 6-second
  mic reopen and the Sarvam voice by eye and ear.
- Once `GEMINI_API_KEY` is set, run the live answer key:
  `cd backend && RUN_LIVE=1 .venv/bin/pytest -m live -v`.

## Completed

- 2026-11-28: Wrote the context docs in `docs/context/` from the 8-step brief.
- 2026-11-28: Unit 1 scaffold.
  - Backend: `main.py` (FastAPI, configurable CORS, `GET /api/health`),
    stub `database.py` and `parser.py`, `requirements.txt`, `.env.example`
    and `.env` (no keys yet), `pytest.ini`, and health and CORS tests.
    `.venv` is created.
  - Frontend: Vite + React + TypeScript, Tailwind v4 through
    `@tailwindcss/vite`, the ui-context tokens in `src/index.css`,
    `lucide-react`, `src/lib/api.ts`, and a 40/60 shell that shows backend
    health. `.env` sets `VITE_API_URL`.
  - Root `.gitignore`.
  - Checks: `pytest` passes (2 tests), and `npm run build` and
    `npm run lint` (oxlint) pass.
- 2026-11-28: Unit 2, database and seed.
  - `database.py` holds the schema for `customers` and `transactions`.
    CHECK constraints cover `type`, `status` and non-negative amounts, and
    there is a foreign key on `customer_id` (nullable for open follow-ups).
  - It also has indexes, `init_db()` (schema plus seed if empty, called from
    the FastAPI lifespan on startup), `get_connection()`, `list_customers()`
    and `now_utc_iso()`.
  - The 5 seed customers have Roman and Devanagari aliases. Both Rajus share
    the alias "Raju" on purpose, for the ambiguity flow.
  - Checks: `pytest` passes (17 tests). `backend/Bol-Khata.db` is created
    on server start and seeded.
- 2026-11-28: Unit 3, the parser (offline part).
  - `parser.py` has `parse_command(text=… | audio=…, context=…, client=…)`,
    which returns a strict `ParseResult`. Its fields are `intent`,
    `customer_name`, `credit_amount`, `cash_amount`, `total_amount`, `items`,
    `confidence`, `reply`, `confirmation` and `transcript`; extra keys are
    rejected.
  - The context sends customer names and aliases plus the open follow-up.
    Balances and phone numbers are never sent.
  - Gemini gets the audio directly (one call). With `STT_PROVIDER=openai`,
    OpenAI transcribes first; `wispr` raises `ParserUnavailable` until it
    is integrated.
  - Bad or non-JSON output becomes a confidence-0 "clarify" result with the
    unclear-audio reply. A missing key or API error raises
    `ParserUnavailable`.
  - The vocabulary (spoken numbers, credit, payment and undo words) lives
    in data tables, so dialects can be added.
  - The answer key is `tests/fixtures/voice_commands.json`: 19 cases
    covering the success criteria, the number words, Devanagari input,
    mixed entries, a missing amount, the follow-up answers (name, amount,
    haan, nahi), an unknown name and noise.
  - New settings `REPLY_SCRIPT` (default `roman`) and `OPENAI_STT_MODEL`
    were added to the env files.
  - Checks: `pytest` gives 39 passed and 19 live tests skipped.
- 2026-11-28: Unit 4, the ledger rules.
  - `ledger.py`:
    - `apply_parse(conn, result, now)` returns an `Outcome`: status, reply,
      suggestions, transaction_id, changed_customer_id and change.
    - `undo_last(conn, now)`, `match_customers()` and
      `build_parse_context()`.
  - `replies.py` holds the templates and `rupees()` formatting.
  - `database.py` gains a `details` JSON column (auto-migrated) and the
    customer and transaction helpers.
  - The rule order is:
    1. Confidence below the threshold: unclear, and any open question is
       kept.
    2. Undo cancels an open follow-up, otherwise reverses the last saved
       entry within 30 seconds.
    3. A model "clarify" saves nothing.
    4. Haan or nahi answers an open confirmation or new-customer question.
    5. Any other command cancels the open follow-up and is resolved
       fresh: customer match (ambiguous, none or one), then amounts
       (missing or bad), then above ₹10,000, then save.
  - Checks: `pytest` gives 86 passed and 19 live tests skipped. The real
    `Bol-Khata.db` was migrated.
- 2026-11-28: Unit 5, the endpoints.
  - `main.py` is routes only: `GET /api/dashboard`,
    `POST /api/voice-command`, `POST /api/undo-last` and
    `PATCH /api/transactions/{id}`. The DB connection and the parser are
    FastAPI dependencies, so tests override them.
  - New `dashboard.py`. `ledger.edit_transaction()` and
    `delete_transaction()` apply the balance difference and regenerate the
    receipt.
  - `BOLKHATA_DB_PATH` overrides the database file (used by the tests).
  - Checks: `pytest` gives 104 passed and 19 live tests skipped. A smoke
    test on the live server shows the dashboard is correct, and a voice
    command without a key gives a clean 503 with no data change.
- 2026-11-28: Unit 6, the soundbox UI.
  - `src/lib/`:
    - `api.ts`: typed client for all 4 endpoints.
    - `recorder.ts`: MediaRecorder, an AnalyserNode for the waveform, and
      conversion to 16 kHz mono WAV.
    - `sounds.ts`: Web Audio start beep, double chime, low error tone and
      soft beep.
    - `speech.ts`: SpeechSynthesis, preferring `hi-IN`, then `hi*`, then
      `en-IN`.
    - `storage.ts`: localStorage-backed state.
  - `src/components/soundbox/`: `Soundbox`, `StatusPill`, `PushToTalk`,
    `Waveform`, `QuietToggle`, `DemoDrawer` and `demoPhrases`.
  - `App.tsx` loads the dashboard, mounts the soundbox at 40% width, and
    keeps a placeholder right panel.
  - Checks: `npm run build` and `npm run lint` are clean. The dev server
    serves the new code, and a WAV upload through CORS reaches the backend
    (503 without a key, as expected).
  - Not yet verified: a real microphone recording and Hindi TTS in a
    browser. Both need the Gemini key and a manual check.
- 2026-11-28: Unit 7, the companion dashboard UI.
  - `src/components/dashboard/`:
    - `Dashboard`: the tabs, persisted in localStorage.
    - `SummaryCards`: red udhaar, green jama and blue pending.
    - `CustomerTable`: search by name or phone, a row flash, and a
      WhatsApp "Remind" link.
    - `LiveFeed`: the transcript, time ago, an "Undo Ns" countdown on the
      undoable entry, and edit.
    - `EditDialog`: amount fields by type, plus delete with a confirm
      prompt.
    - `Receipts`: WhatsApp-style bubbles with ticks and a per-entry "Send
      on WhatsApp" link.
  - `src/lib/feedback.ts`: shared sounds and speech for voice and dashboard
    actions.
  - `src/lib/format.ts`: `rupees`, `timeAgo` and `clockTime`.
  - `src/lib/useNow.ts`: a 1-second clock.
  - Row-flash keyframes are in `index.css`.
  - `App.tsx` owns the dashboard, quiet mode (shared by both panels), the
    flash and a toast for dashboard-action replies.
  - Checks: `npm run build` and `npm run lint` are clean. The endpoint
    behaviour behind every button is covered by the backend tests.
  - Not yet verified in a browser: the visual layout, and the flash,
    undo and edit flows with real entries. These need the Gemini key (or
    the demo drawer once the key is set).
- 2026-11-28: Sarvam text-to-speech (an extra unit, requested by the user).
  - `backend/tts.py`, with `POST /api/tts` (text in, MP3 out, 503 means
    fall back) and `GET /api/tts/usage`.
  - `frontend/src/lib/speech.ts` tries Sarvam first and falls back to the
    browser voice. The fallback now prefers Natural or Google Hindi voices.
  - `tests/test_tts.py` uses a mocked Sarvam (11 tests).
    `tests/conftest.py` isolates tests from `.env`.
  - Checks: `pytest` gives 117 passed and 19 live tests skipped, and the
    frontend build and lint are clean. One live call ("नमस्ते", 6
    characters) returned a real MP3.
- 2026-11-28: Deployed to Cloud Run for friend testing (user decision: deploy
  as-is and collect feedback before adding or removing features).
  - Project `cohesive-photon-506109-r9`, service `bol-khata`, region
    `asia-south1`, revision `bol-khata-00001-fp7`.
  - URL: https://bol-khata-782729728992.asia-south1.run.app
  - Secrets `gemini-api-key` and `sarvam-api-key` were created from
    `backend/.env`. The compute service account has secretAccessor.
  - The Cloud Build Docker build passed on the first try.
  - Smoke test passed: app, SPA route, manifest and health all 200; the
    language is `hi`. A real Gemini command saved ₹150 in 2.1 seconds and
    was undone. Sarvam TTS returned MP3.
  - Known limits shared with the user: one shared khata and language for
    all testers, iPhone may not auto-play replies, data resets if the
    instance is replaced, and the always-on instance costs money (set
    min-instances to 0 after testing).
- 2026-11-28: Docker, Git and the phone experience (requested by the user).
  - `Dockerfile` (multi-stage, non-root, `$PORT`), `.dockerignore` (no
    `.env`, DB or caches), and `docker-compose.yml` (:8080, `bolkhata-data`
    volume, healthcheck).
  - FastAPI serves the frontend build, with 2 new tests.
    `deploy/deploy-cloud-run.sh` and `deploy/cloudrun.env.yaml`, plus
    `docs/deploy.md`.
  - `git init` on `main` with no commit. Ignored files were verified (both
    `.env` files, the DB, `.venv`, `node_modules`, `dist` and `tts_cache`).
  - Phone UI: `useMediaQuery`, a phone layout in `App.tsx` with the
    soundbox as a bottom sheet and a `SoundboxHandle` (toggle/cancel), the
    5-slot `BottomNav` with the centre mic, a full-height `PhoneFrame` with
    safe areas, 16 px inputs, the manifest, a new icon (the Vite favicon was
    removed), and theme/apple meta tags.
  - Checks: `pytest` gives 190 passed. The frontend build and lint are
    clean.
  - A production-style run on :8080 served `/`, a SPA route, the manifest,
    the icon, `/api/health` and `/api/settings` with 200s, and immutable
    asset caching. The build contains no dev API URL.
  - Not yet verified: a real Docker build (Docker isn't installed on this
    Mac), a Cloud Run deploy, and a real phone.
- 2026-11-28: New customer by voice (requested by the user).
  - Parser: an `add_customer` intent and a `phone` field. The prompt
    covers spoken digits (nau, aath…, double/triple) and keeps "credit to
    an unknown name" separate from onboarding.
  - Ledger:
    - `_voice_new_customer`: ask for a missing name, ask again for a bad
      number, otherwise read back with spaced digits, the opening due and
      any similar-name or phone warning, then wait for haan/nahi.
    - `_create_from_voice` creates the customer and the opening entry.
  - DB: the `add_customer` type, plus a CHECK-rebuild migration. The live
    `Bol-Khata.db` migrated with all 11 entries and 5 customers kept.
  - A demo phrase was added in each language. The answer key has 4 new
    onboarding cases, all passing on real Gemini.
  - Checks: `pytest` gives 188 passed and 26 live tests skipped, and the
    frontend build and lint are clean.
- 2026-11-28: Add/edit customer and app language (requested by the user).
  - Backend:
    - `ledger.add_customer` / `update_customer` (with similar-name and
      phone warnings, a `force` override, and the opening due as a
      "purana baaki" entry) and `normalize_phone`.
    - `POST`/`PATCH /api/customers`.
    - A `settings` table, `ledger.current_language` / `set_language`, and
      `GET`/`PUT /api/settings`.
    - The parser `Language` type (`hi`, `hinglish`, `en`) replaces the
      reply script, with an English prompt rule and English unclear reply.
    - `replies.TEMPLATES` covers all 3 languages, including Yes/No chips;
      `LANGUAGE_INFO` gives the speech codes.
    - TTS takes a `language_code`, with a `SARVAM_SPEAKER_EN` voice
      (default `simran_en_customer`).
  - Frontend:
    - `lib/i18n.ts` holds every UI string in 3 languages, demo phrases per
      language, `LangContext` and `useT`. All components are translated.
    - New `CustomerForm` and `LanguageSheet` bottom sheets, the
      Naya-customer button on Home, and edit details in the profile.
    - Speech follows the language (`setSpeechLanguage`).
  - Checks: `pytest` gives 178 passed and 22 live tests skipped, and the
    frontend build and lint are clean.
  - A real-Gemini English run on a temp DB passed: credit, mixed, unknown
    name → Yes → saved, add customer, and an English WhatsApp receipt.
  - Not yet checked by ear: the Sarvam English voice
    (`simran_en_customer` is from Sarvam's docs examples).
- 2026-11-28: The right panel is now an Android phone app (requested by the
  user).
  - `PhoneFrame` (bezel, status bar with a live clock, gesture bar),
    `BottomNav` (Khata / Entries / WhatsApp, persisted as
    `bolkhata.screen`) and an app bar.
  - `SummaryCards` became a hero card plus tiles. `CustomerList` replaced
    `CustomerTable`, which was deleted.
  - The profile is now a full-screen push with a back arrow, and the keypad
    and edit windows are bottom sheets.
  - The toast moved above the bottom nav.
  - Checks: the frontend build and lint are clean. Not yet checked by eye
    in a browser.
- 2026-11-28: Manual control (requested by the user).
  - `ledger.add_manual_entry()` and `POST /api/transactions`, with 9 new
    API tests.
  - Frontend: `AmountDialog` (a big keypad, Indian-formatted amount, an
    optional item note, and a "pakka?" step above ₹10,000).
  - The profile has Udhaar likho / Jama karo buttons and edit/delete on
    every entry card. `EditDialog` accepts profile entries and has larger
    inputs.
  - Checks: `pytest` gives 155 passed and 22 live tests skipped, and the
    frontend build and lint are clean.
- 2026-11-28: Unit 8, the follow-up flows.
  - Recordings shorter than 0.6 seconds are ignored silently, client-side,
    with no request.
  - Recordings whose loudest 20 ms frame is below an RMS of 0.015 are
    treated as silence. A manual recording gives a local amber "unclear"
    reply with no Gemini call. A silent auto-window just keeps the
    question open.
  - Low-confidence and unclear server replies turn the soundbox amber and
    are spoken.
  - `SuggestionChips` come from `dashboard.open_follow_up.suggestions`
    (names, ₹ amounts, Haan/Nahi). They survive an unclear answer and a
    reload, and a tap sends the chip text.
  - After a follow-up question finishes speaking, the mic reopens for 6
    seconds with a countdown bar, but only if mic permission is already
    granted. A tap answers early.
  - The dashboard payload now includes `unclear_reply`, in the configured
    script.
  - `announce()` resolves when speech ends.
  - Checks: `pytest` gives 147 passed and 22 live tests skipped, and the
    frontend build and lint are clean.
  - A real-Gemini end-to-end run on a temp DB passed: Raju clarify, a
    reload restoring the question, "Raju Verma" saving to him only, voice
    undo, the ₹230/₹250 mismatch, and an unknown name with "Haan" creating
    it. Each call took 1.1 to 1.7 seconds.
  - Not yet verified: the mic and auto-reopen behaviour in a real browser.
- 2026-11-28: Itemized entries, dated receipts and the customer profile
  (requested by the user).
  - Parser: an `Item` model `{name, quantity, unit, amount}` with unit
    normalization. The prompt covers quantity words (aadha, paav, dedh…),
    never splitting a total across items, and keeping a spoken total as
    said.
  - Ledger: `item_sum()`. The bill total is the spoken total, or else the
    item sum when every item is priced.
  - An item-sum versus spoken-total mismatch raises `AmountMismatch`. That
    becomes a `needs_clarification` follow-up with `details.kind =
    "amount_mismatch"` and `options`, plus chips like ["₹230", "₹250"].
  - The chosen amount is saved with `amount_confirmed`, which carries
    through a later ₹10,000 confirmation.
  - Receipts are dated (IST) and itemized.
  - New `GET /api/customers/{id}` (`dashboard.build_customer_profile`).
  - Frontend: a `CustomerProfile` slide-in panel over the dashboard; table
    rows and names open it, and the soundbox stays usable. The live feed
    shows item chips.
  - Spoken save replies no longer state the total balance (user request).
  - Checks: `pytest` gives 147 passed and 22 live tests skipped. The 3 new
    live item cases pass against real Gemini. The frontend build and lint
    are clean.
- 2026-11-28: Fix for every command failing.
  - Cause: Google retired `gemini-2.5-flash` for new keys (404).
  - `parser.GeminiClient` now takes an ordered model chain, a thinking
    level and fail-fast HTTP options. `GEMINI_MODEL`,
    `GEMINI_FALLBACK_MODELS` and `GEMINI_THINKING_LEVEL` were updated in
    `.env` and `.env.example`.
  - Added 7 fallback tests.
  - Checks: `pytest` gives 124 passed and 19 live tests skipped. A
    live-server end-to-end run of "Sharma ji ke khate mein dedh sau add kar
    do" saved ₹150 in 1.8 seconds; it was undone right after, and Sharma
    Ji is back at ₹450.

- 2026-11-28: Hackathon readiness.
  - `docker-compose.yml` reads `backend/.env` as optional
    (`required: false`), so the app starts without a `.env`.
  - `parser.ParserKeyMissing` (a subclass of `ParserUnavailable`) and the
    `key_missing` reply say "key not set" instead of "service down". The
    dashboard has `voice_ready`; the soundbox shows a "voice off: key not
    set" note.
  - Added a root `README.md`.
  - Checks: `pytest` gives 192 passed and 26 live tests skipped; lint and
    build are clean. The built app, served with no keys, loads (200) with
    5 customers; voice returns 503 "key not set"; TTS returns 503, so the
    browser voice is used.
    `docker compose` itself wasn't run locally (Docker isn't installed);
    the same Dockerfile built in Cloud Build.

- 2026-11-28: Live updates across phones.
  - Cause: the frontend loaded `GET /api/dashboard` once and then only
    updated from its own responses. With several testers on one shared
    khata, receipts and entries made on another phone never appeared
    without a reload.
  - `App.tsx` now polls the dashboard every 3 seconds while the tab is
    visible, and refreshes on returning to the tab. An answer older than
    the device's own latest result is dropped. A new saved entry from
    elsewhere flashes its row. `getDashboard` uses `cache: 'no-store'`.
  - Checks: lint, type check and build are clean. Not yet verified with two
    real devices.

## In Progress

- None yet.

## Next Up

Build these units in order. Each one is verified before the next starts.

1. **Scaffold** (brief step 1). Create `backend/` with `main.py`,
   `database.py`, `parser.py`, `requirements.txt` (with FastAPI, uvicorn,
  Pydantic, OpenAI, rapidfuzz, python-multipart and python-dotenv; no
  RabbitMQ or Gemini) and `.env.example` (`OPENAI_API_KEY`,
  `WISPR_API_KEY`), and
   FastAPI with CORS and a health route. Create `frontend/` with Vite, React
   and Tailwind. Add a root `.gitignore` covering `.env`, `*.db`, `.venv`
   and `node_modules`.
2. **Database and seed** (step 2). Create the schema for `customers` and
   `transactions`, and seed 5 customers with aliases and phone numbers when
   the database is empty. Add tests.
3. **Parser** (step 3). Build the transcription and voice-to-JSON prompt,
   validate it with a strict Pydantic schema, and create the fixture set.
   Add offline tests with a mocked LLM.
4. **Ledger rules** (step 4a). Add fuzzy matching, ambiguity handling,
   pending amount, the high-value confirmation, the low-confidence rule, the
   follow-up resolution and the mixed-math recheck. Add tests.
5. **Endpoints** (step 4b). Build `GET /api/dashboard`,
   `POST /api/voice-command`, `POST /api/undo-last` and
   `PATCH /api/transactions/{id}`. Add tests.
6. **Soundbox UI** (step 5). Build the layout shell, push-to-talk, the
   waveform, sounds, TTS, quiet mode and the demo drawer.
7. **Dashboard UI** (step 6). Build the summary cards, the ledger table with
   search, the row flash, WhatsApp reminders, and the feed and receipts tabs.
8. **Follow-up flows** (step 7). Add the 0.6-second discard, the unclear-audio
   flow, suggestion chips with the 6-second mic reopen, voice undo and
   restoring state on reload.
9. **Live verification** (step 8). Run the six success-criteria commands by
   voice and through the demo drawer.

## Open Questions

- **Wispr Flow access.** There are official docs
  (https://api-docs.wisprflow.ai/), but access may need a request. Build the
  Wispr adapter only once a key is available.
- **Reply script.** The brief said Roman-script Hindi, but the audience is
  Hindi-first. Should replies and WhatsApp confirmations use Devanagari
  ("₹150 उधार लिख दिया") or Roman ("₹150 udhaar likh diya")? Devanagari
  also sounds much better with `hi-IN` text-to-speech. Proposed default:
  Devanagari for spoken replies and WhatsApp messages, configurable.
- **Sarvam speaker voice.** The default is `ritu_hi_customer` (a Hindi
  persona listed in Sarvam's v4-flash docs; the docs don't state gender).
  The user should listen and pick another with `SARVAM_SPEAKER` if needed.
  Changing the speaker re-bills each sentence once.

## Architecture Decisions

Resolved with the user on 2026-11-28:

- **Gemini is the default AI for speech-to-text and parsing, in one call.**
  OpenAI and Wispr Flow are optional `STT_PROVIDER` switches. Why: the user
  wants a free option that works well for the demo. Gemini's free tier needs
  no card, and it did better than OpenAI on Indian speech in the Josh Talks
  benchmark. Wispr API access is not available yet. (This replaces the
  earlier OpenAI + Wispr decision.)
- **No RabbitMQ.** Commands are processed synchronously in the request.
  Why: single-shop, one-command-at-a-time use doesn't need a queue. Add one
  only if a later requirement calls for it.
- **Unknown names are confirmed before a customer is created.** The backend
  fuzzy-matches existing customers first; if none matches, it asks "naya
  khata banaun?" and creates the customer only after "haan". Why: this
  prevents duplicate accounts from mis-heard names.
- **Hindi first.** The target users are Bihari shopkeepers. Hindi is the
  primary input and reply language, and Hinglish is tolerated. Bhojpuri and
  Magahi come in a later phase, so keep vocabulary and templates
  extensible. Why: this matches the target audience.
- **WhatsApp messages are per-entry confirmations to the customer** (items,
  exact amount recorded, new balance). There are no daily summaries for
  customers. Why: so the customer can verify that only what they bought was
  recorded.
- **The confidence threshold is 0.7**, configurable through
  `CONFIDENCE_THRESHOLD`. Why: the user chose about 0.65 to 0.7, and the
  stricter value avoids unsafe saves.
- **Balance checks appear in the live feed** as read-only `info` rows.
- **Demo drawer phrases are Hindi**, taken from the step-8 test commands.

- **The language is one app-wide setting stored on the backend.** Why: the
  backend writes the spoken replies and WhatsApp text, so it must know the
  language, and it survives a reload. The UI reads it from the dashboard.
  Hinglish (Roman) stays a separate option from हिन्दी because Roman-script
  replies were the original brief.
- **One Cloud Run service, SQLite in the container, exactly one instance.**
  Why: it's the simplest demo deploy (one URL, no CORS). The data resets
  when the instance is replaced, which is acceptable for a demo but not for
  real shops (move to Cloud SQL or Firestore later).
- **End-of-speech detection sends a recording after about 1.2 seconds of
  silence** (requested by the user, 2026-11-28; previously the shopkeeper
  had to tap or release, and the answer window always took 6 seconds).
  - `recorder.ts` polls the mic RMS every 50 ms.
  - Room noise is measured between 150 and 450 ms, which skips the start
    beep. The speech threshold is the larger of 0.02 and 2.5 × room noise.
  - Speech counts as started after 200 ms of voiced audio, and ends after
    `END_SILENCE_MS` (1200) of quiet.
  - With no speech, recording ends after 6 seconds in the answer window or
    8 seconds manually.
  - Hold-to-talk and tap-again still work.
  - Leading and trailing silence is trimmed (with 250 ms of padding) before
    upload.
  - Tune `END_SILENCE_MS` in `Soundbox.tsx` if shopkeepers get cut off
    mid-sentence (raise it) or the wait still feels slow (lower it, but
    not below about 800).
- **Voice onboarding always reads back before creating.** Why: names and
  especially 10-digit numbers are easy to mishear, and a wrong number would
  send WhatsApp messages to a stranger. Spaced digits make TTS read them
  one by one.
- **Customer warnings, not blocks:** a similar name or the same phone asks
  first, and the shopkeeper can continue. Why: a shop can have two real
  Rajus, and family members share phones.
- **Design rule (user, 2026-11-28): keep it simple enough for someone who
  cannot read.** Every feature must work by speaking and listening, with
  colours and big numbers as the only visual cues. Avoid forms, reports,
  charts and settings. Don't build a Khatabook-style feature set. Proposed
  but not yet approved: a simple-mode dashboard (big customer cards, tap
  to hear), tap-to-hear everywhere, new customers by voice with phone
  read-back, corrections by voice, and "aaj ka hisaab".
- **Manual entries use a numeric keypad, not a text form.** Why: digits
  are the one thing a low-literacy shopkeeper reliably reads, and the only
  text field (the item note) is optional.
- **Item prices:** an item's price is saved only when spoken. With only a
  total, the total is saved and the items stay unpriced. A mismatch between
  the item sum and the spoken total asks the shopkeeper which is right.
  (User decisions, 2026-11-28.)
- **The profile is a slide-in panel over the dashboard**, not a separate
  page. Why: the user asked for it to look professional and fit the
  dashboard, and the soundbox stays usable while it's open.
- **Spoken save replies omit the total balance.** Why: the user asked that
  only the added or received amount be spoken. Undo, edit and delete
  replies still mention the new balance, and WhatsApp confirmations still
  show it.
- **The Gemini model is `gemini-3.5-flash-lite` with
  `GEMINI_THINKING_LEVEL=minimal`, falling back to `gemini-3.5-flash` and
  then `gemini-3.8-flash`** (`GEMINI_FALLBACK_MODELS`).
  - Why: on 2026-11-28, `gemini-2.5-flash` returned 404 ("no longer
    available to new users"), so every command failed with the
    "seva band hai" reply.
  - `gemini-3.8-flash` returned 503 (high demand), 3.7-flash took 52
    seconds, and 3.5-flash took 13 seconds with default thinking.
  - 3.5-flash-lite with minimal thinking parsed the test command correctly
    in about 1.6 seconds.
  - The client fails fast: one SDK attempt and a 20-second timeout. It
    moves to the next model on 404, 429, 500 or 503. A model that rejects
    the thinking level is retried without it. Other errors (such as
    auth) stop immediately.
- **Text-to-speech uses Sarvam Bulbul `bulbul:v4-flash` through the
  backend, and falls back to the browser voice.** Why: the browser voice
  sounded odd. Sarvam has natural Indian Hindi voices, and v4-flash is the
  cheapest model Sarvam documents (₹20 per 10K characters).
  - The user has only 100 credits, so each unique sentence is cached on
    disk and billed once.
  - `SARVAM_CHAR_BUDGET` (default 30,000 characters) hard-caps spending.
  - Replies longer than 300 characters are refused.
  - Quiet mode never calls Sarvam.
  - Tests never use the real key (`tests/conftest.py` removes it).
  - The frontend stops asking for the rest of the page load after a 503.
  - Check spending with `GET /api/tts/usage`.
- **Replies are in Devanagari** (`REPLY_SCRIPT=devanagari`), as the user set
  in `.env`. Sarvam asks for Indic words in native script.
- **Tests are isolated from `backend/.env`** by `tests/conftest.py`, which
  fixes the reply script, threshold, STT provider, DB path and TTS cache.
  Why: importing `main` loads `.env`, and the user's settings broke the
  parser tests.
- **WhatsApp confirmations are simulated bubbles plus a manual "Send on
  WhatsApp" `wa.me` link** for each entry. This was the proposed default
  for the open question. Real automatic sending needs the WhatsApp
  Business API and is out of scope.
- **Dashboard actions (undo, edit, delete) speak and beep like voice
  commands**, follow quiet mode, and show their reply in a toast. Why: one
  consistent feedback path, and the shopkeeper hears that the balance was
  corrected.
- **The undo countdown uses the browser clock** against the server's
  `undo_expires_at`. This is fine while the frontend and backend run on the
  same machine; a deployed setup would need the clock offset from
  `server_time`.
- **The browser uploads 16 kHz mono WAV**, converted from the
  MediaRecorder output. Why: Chrome and Firefox record WebM and Safari
  records MP4, while Gemini's documented audio formats are WAV, MP3, AIFF,
  AAC, OGG and FLAC. WAV works everywhere at about 32 KB per second.
- **Push-to-talk supports hold and tap.** Holding for more than 400 ms
  sends on release. A quick tap starts recording and a second tap sends.
  Recording auto-stops at 15 seconds. Why: hold is natural on a counter,
  and tap is easier with a trackpad or the browser's first mic-permission
  prompt.
- **Quiet mode turns off all speech**, so the reply is shown on screen
  only, with a soft beep instead of the chime. Error tones still play.
  Why: replies often state balances, and the brief asks that nearby
  shoppers not hear them.
- **Sound mapping:** saved, undone, edited, deleted and cancelled play the
  double chime. Follow-up questions and balance checks play the soft beep.
  Unclear, error, nothing-to-undo and not-editable play the low tone.
- **Demo drawer:** the 5 step-8 commands (standard credit, mixed, Raju,
  balance check, payment). Voice undo is tested by speaking, or with the
  feed's undo button (unit 7).
- **The mic auto-reopens only when permission is already granted**, and
  only after the question has finished speaking. Why: it avoids a
  surprise permission prompt for judges who use only the demo drawer, and
  stops the mic recording the soundbox's own voice.
- **Silent recordings are rejected in the browser** before any Gemini
  call. Why: it saves free-tier quota, and the answer is instant.
- **The open question is restored on reload** when the soundbox mounts,
  from `dashboard.open_follow_up`. This was pulled forward from unit 8
  because it was a one-line change.
- **The feed button can undo only the most recent saved entry**, and only
  within 30 seconds (`can_undo`, `undo_expires_at`). Older entries are
  fixed through edit or delete. Why: the brief's undo reverses "the most
  recent transaction".
- **Total pending counts only positive balances.** Why: an advance (a
  negative balance) is not money owed.
- **Editing an older entry does not rewrite `balance_after` on later
  entries.** Their receipts show the balance as it was when they were sent,
  just as a real WhatsApp message would.
- **"Today's" totals count saved entries by `created_at`** from local
  midnight in Asia/Kolkata. Undone and deleted entries drop out.
- **The rules live in `ledger.py` and the wording in `replies.py`**, not
  in `main.py`. Why: `main.py` would otherwise mix routes, rules and text,
  and the rules are easier to test without HTTP.
- **Name matching uses `rapidfuzz` `token_sort_ratio`** over the name and
  every alias. A score of 80 or more counts as a match, and candidates
  within 8 points of the best are treated as ambiguous. Why: whole-string
  similarity keeps "Raju Verma" from matching Raju Kumar's "Raju" alias,
  while "Raju" alone matches both.
- **Saying undo while a question is open cancels the question** instead of
  reversing an older saved entry. Why: "galat ho gaya" at that moment
  refers to the entry being asked about.
- **The ₹10,000 check uses the largest of credit, cash and total**, and
  exactly ₹10,000 does not need confirmation ("above ₹10,000" in the
  brief).
- **A mixed entry changes the balance by its credit part only.** The cash
  part pays for the current purchase, not the old balance. A payment
  reduces the balance by its cash, and balances may go negative (an
  advance).
- **A confirmed high-value entry is saved from the stored follow-up
  amounts**, not from re-parsed speech. Why: "haan" carries no amount, and
  the shopkeeper confirmed the number that was read back to them.
- **Parser JSON has three fields beyond the brief's seven:**
  `total_amount` (so the backend can recheck the mixed math), `confirmation`
  (yes, no or null, for the follow-up answers) and `transcript` (what was
  heard, stored as `raw_transcript`).
- **Follow-up answers come back as the complete merged entry.** For
  example, "Raju Verma" while the Raju question is open returns credit, Raju
  Verma, ₹80. Why: `main.py` then applies one set of rules to every result.
- **The parser's `reply` is provisional.** The parser doesn't know
  balances, so `main.py` (unit 4) writes the final reply from templates
  whenever a rule fires (clarify, pending amount, confirmation, new
  customer) or a balance must be stated.
- **The reply script defaults to Roman,** following the original brief,
  until the open question is answered. `REPLY_SCRIPT=devanagari` switches
  it.
- **Seed aliases include Devanagari forms** (for example "रमेश चाचा"). Why:
  Gemini may return Hindi names in Devanagari, and fuzzy matching does not
  work across scripts.
- **Timestamps are stored as ISO 8601 UTC strings** (`+00:00`), and
  Asia/Kolkata "today" is computed at query time. Why: one unambiguous
  stored form, and the display timezone stays a query concern.

Earlier decisions:

- **Open follow-ups are stored as transaction rows** with the status
  `needs_clarification`, `pending_amount` or `needs_confirmation`, and they
  never affect balances. Why: the clarify and confirm flows must survive a
  page reload (brief step 7) while still "not saving" the entry.
- **The parser receives the open follow-up as context.** It decides whether
  the new utterance answers it (for example, "Raju Verma", "150" or "haan")
  or is a new command. Why: answers are short and only make sense with the
  question. Proposed addition: an optional `confirmation` field (yes, no or
  null) next to the seven required JSON fields.
- **The backend recomputes the mixed-entry math.** Why: LLM arithmetic is not
  reliable enough for a ledger.
- **Undo and delete are soft** (status `undone` or `deleted`), with the
  balance reversed. Why: this keeps an audit trail and makes the feed
  history consistent.
- **An `updated_at` column is added to `transactions`.** Why: the 30-second
  undo window must count from the moment an entry was saved, which can be
  later than `created_at` for confirmed follow-ups.
- **Money is stored as integer rupees.** Why: kirana amounts are whole
  rupees, and integers avoid rounding errors.

## Session Notes

- The source brief is the user's 8-step build description (in the chat on
  2026-11-28). These docs capture all of it, so read these docs instead of
  re-asking.
- 2026-11-28: The user is reviewing all the docs before implementation
  starts. Do not start unit 1 until they say go.
- The repo is not under git yet. Run `git init` when scaffolding, if the user
  agrees.
