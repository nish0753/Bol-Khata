# AI Workflow Rules

## Approach

Build Bol-Khata incrementally with a spec-driven workflow. The files in
`docs/context/` define what to build (`project-overview.md`), how to build it
(`architecture.md`, `code-standards.md`, `ui-context.md`) and where things
stand (`progress-tracker.md`). Implement against these specs and do not infer
or invent behaviour. The build follows the units listed under "Next Up" in
`progress-tracker.md`, in order.

## Scoping Rules

- Work on one feature unit at a time.
- Prefer small, verifiable increments over large speculative changes.
- Do not combine unrelated system boundaries in a single implementation step.

## When to Split Work

Split an implementation step if it combines:

- Backend ledger rules or endpoints and frontend UI changes.
- Parser prompt changes and database schema changes.
- More than one endpoint, or behaviour not clearly defined in the context
  files.

If a change cannot be verified end to end quickly, the scope is too broad.
Split it.

## Handling Missing Requirements

- Do not invent product behaviour that is not defined in the context files.
- If a requirement is ambiguous, resolve it in the relevant context file
  before implementing.
- If a requirement is missing, add it as an open question in
  `progress-tracker.md` before continuing.

## Protected Files

Do not modify the following unless explicitly instructed:

- `backend/.env` (real secrets). Edit `.env.example` instead.
- `backend/Bol-Khata.db`. Change data through code or the seed function only.
- `frontend/package-lock.json`, except through `npm install`.
- `backend/tests/fixtures/voice_commands.json` expected values (the answer
  key). Add new cases; change existing expectations only when the user agrees.

## Keeping Docs in Sync

Update the relevant context file whenever implementation changes:

- System architecture or boundaries
- Storage model decisions (tables, columns, statuses)
- Code conventions or standards
- Feature scope

## Before Moving to the Next Unit

1. The current unit works end to end within its defined scope.
2. No invariant defined in `architecture.md` was violated.
3. `progress-tracker.md` reflects the completed work.
4. `pytest` passes in `backend/`, and `npm run build` and `npm run lint` pass
   in `frontend/` once it exists.
5. From the parser unit onward, the fixture set has no unsafe saves, and the
   success-criteria commands still pass.
