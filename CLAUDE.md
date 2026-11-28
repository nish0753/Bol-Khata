# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Read first

This project is built spec-first. Before implementing anything:

1. Read every file in `docs/context/`: `project-overview.md`,
   `architecture.md`, `code-standards.md`, `ui-context.md` and
   `progress-tracker.md`.
2. Follow `docs/context/ai-workflow-rules.md`. Build one unit at a time from
   "Next Up" in `progress-tracker.md`, and do not invent behaviour that the
   specs don't define.
3. After each unit, update `progress-tracker.md`.

## What this is

Bol-Khata is a voice-first kirana ledger. A FastAPI backend (`backend/`) and a
SQLite database turn spoken Hindi (shopkeepers in Bihar) into ledger entries.
Gemini (free tier) does the speech-to-text and parsing in one call; OpenAI and
Wispr Flow are optional speech-to-text switches. A React + Vite + Tailwind frontend (`frontend/`) shows a soundbox
panel and a companion dashboard.

## Commands

See the Commands table in `docs/context/code-standards.md`. In short: run the
backend with `cd backend && uvicorn main:app --reload --port 8000`, the
frontend with `cd frontend && npm run dev`, and the tests with
`cd backend && pytest`. The production image runs with `docker compose up --build`
(:8080); Cloud Run deploys use `deploy/deploy-cloud-run.sh` (see `docs/deploy.md`).

## Key rules

The invariants in `docs/context/architecture.md` are the most important:

- Balances change only when an entry enters or leaves status `saved`.
- Nothing is saved for ambiguous or unknown names, missing amounts, amounts
  above ₹10,000 without a yes, or confidence below 0.7.
- `parser.py` never touches the database. `ledger.py` is the only module that
  saves entries or changes balances.
