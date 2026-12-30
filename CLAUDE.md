# VidhiSangh — Claude onboarding & project instructions

> **New machine / new session? START HERE.** This file is auto-loaded by Claude Code.
> The per-machine `.claude` memory does **not** travel with this folder, so the full
> project state now lives in-repo. **Taking over from another session or tool? Read
> [docs/HANDOVER.md](docs/HANDOVER.md) first** (state as of the last hand-off, prod
> access, open items in priority order). Then these three, in order:
> 1. [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) — everything that is **built** (the source of truth).
> 2. [docs/FUTURE_DELIVERABLES.md](docs/FUTURE_DELIVERABLES.md) — everything **to do** (deferred/parked work + why).
> 3. [docs/ROADMAP.md](docs/ROADMAP.md) — phase-by-phase plan with ✅/🚧/⬜ status.

## What this is
VidhiSangh is the **professional network of India's legal fraternity**, on LinkedIn's pattern: the feed
(Home), My network, Groups, Messages, a professional profile. **The network comes first since 30 Dec 2026**
(owner, after member feedback), and **My desk, matters and the practice tools (documents, calendar, clients,
CRM, billing, payments, analytics, admin) stay as a free service** (owner, the same day). **Gone from the
app:** legal research, case search, the Bare Acts reader, the knowledge library, Daily, the news page, the
course, the marketplace, the Subscription screen, **and all case data**: no judgment or advocate pages, no AI
headnotes, the 5.9-million-judgment corpus is parked outside the app. The code for the retired parts is
still here (it was a multi-tenant practice SaaS: LinkedIn + Clio + Harvey AI + LexisNexis; Phases 1–6 built),
switched off by flags: `frontend/src/app/core/product/network-only.ts` (`NETWORK_ONLY`, `PRACTICE_TOOLS`,
`CASE_DATA`, `isRetired()`: menu, routes, settings, help) and `backend/app/core/product.py`
(`settings.NETWORK_ONLY`, env `VS_NETWORK_ONLY`: the morning network digest instead of Daily, official posts
= legal news only, retired jobs stand down; `settings.CASE_DATA`, env `VS_CASE_DATA`, default off: judgment
and advocate pages and the research APIs answer 410, corpus jobs exit). **Do not add features to the retired
areas or link to them**; new work is about connecting people and getting them to post. The public pages that
stay are the Bare Acts (`/acts/…`), the tools (`/tools/…`) and the cause lists (`/courts/…`), as search
doorways whose only call to action is joining the network. The backend tests run with `VS_NETWORK_ONLY=false`
and `VS_CASE_DATA=true` (`tests/conftest.py`) so the retired modules stay covered;
`tests/test_network_only.py` covers the product as it runs.

## Stack
- **Backend**: Python 3.13, FastAPI, async SQLAlchemy 2, Alembic, PostgreSQL with **row-level security** (RLS) for tenant isolation. Modular monolith, DDD bounded contexts.
- **Frontend**: Angular 21 (standalone components, signals), Angular Material, Tailwind CSS.
- Location: `c:\GIT\VidhiSangh` (this folder). **Not currently a git repo** — see PROJECT_STATUS “Preserving work”.

## Run & test (Makefile targets exist — `make help`)
```
# Backend  (cwd: backend/)
.venv/Scripts/python.exe -m uvicorn app.main:app --reload      # API → http://localhost:8000/api/v1/docs
.venv/Scripts/python.exe -m pytest -q                          # tests (SQLite, hermetic) — 112 passing
# Frontend (cwd: frontend/)
npm start                                                      # → http://localhost:4200
npm run build                                                  # production build: generates the bare-act pages, then ng build (use `> log 2>&1`, NOT `| tail`, when backgrounding — it hangs)
```
**On a fresh machine, recreate the environments** (`.venv/` and `node_modules/` are gitignored and may not be portable):
```
cd backend  && python -m venv .venv && .venv/Scripts/python.exe -m pip install -e ".[dev]"
cd frontend && npm install
```
Tests run on **SQLite** and need no Postgres/Redis. Running the real app needs Postgres (see `.env.example`; copy to `backend/.env`).

## Conventions you MUST follow (match the existing code)
- **Module shape** (one bounded context per folder under `backend/app/modules/<name>/`): `models.py → schemas.py → repository.py → service.py → router.py`. Register the model in `app/db/base.py` (import + `__all__`) and the router in `app/api/v1/router.py`.
- **Every schema change = a new Alembic migration** in `backend/alembic/versions/` (sequential id `00NN_...`, `down_revision` chained). Latest is **0099**.
- **Tenant-scoped tables** extend `TenantScopedBase` and get an RLS policy in their migration (copy the `tenant_isolation` USING/WITH CHECK block from any recent migration, e.g. `0029_api_keys.py`). **Global/cross-tenant tables** (network, marketplace, notifications, oauth_states, webauthn_challenges) extend `AuditedBase` — no RLS. Repos still filter by `tenant_id` explicitly so isolation holds under the SQLite tests (no RLS there).
- **RBAC**: `require_permission("code")`; codes are catalogued in `app/modules/identity/rbac.py`. `has_permission` needs the EXACT code (no hierarchy). `org_admin` (the default signup role) holds every code via `ALL_PERMISSION_CODES`.
- **Pluggable seams** (real impl + mock/log fallback + `set_*` test hook, chosen by env): `app/core/storage.py`, `payments.py`, `channels.py` (notifications), `webhook_transport.py`, `oauth.py`, `webauthn.py`. Follow this pattern for any new external integration; tests inject the mock via `conftest.py`.
- **Async gotchas** (already hit): build a relationship collection BEFORE the first flush (appending to a flushed relationship → `MissingGreenlet`); `await session.refresh(obj)` before reading a server-side `updated_at` after a 2nd flush. **`session_scope(bypass_rls=True)` is transaction-local**: every `session.commit()` drops the bypass and the next query on a tenant-scoped table (`users`!) silently returns nothing on Postgres (SQLite tests cannot catch it). A job that commits mid-way must re-run `apply_rls_context(session, None, bypass=True)` after each commit (see `brief/service._commit`).
- **Dates are dd/mm/yyyy everywhere.** Never use `<input type="date">` / `datetime-local` (the browser renders them in its own locale — the user saw mm/dd/yyyy); use `<vs-date-input [(ngModel)]>` (`withTime` for date-times; model stays the ISO string the API expects). Display with `| date` (default is `dd/MM/yyyy` via `DATE_PIPE_DEFAULT_OPTIONS`; date-times `'dd/MM/yyyy, h:mm a'`), never a raw ISO string. `LOCALE_ID` is `en-IN`.
- **Mobile apps** (Capacitor, `frontend/android` + `frontend/ios`, guide in [docs/MOBILE.md](docs/MOBILE.md)): save files with `saveBlob()` from `@core/platform/save-file` (never `<a download>`), build links for other people with `publicOrigin()` (never `location.origin`), branch on `isNativeApp()`. `npm test` enforces this. App build: `npm run build:mobile`.
- **Frontend**: standalone signal components, `firstValueFrom`, `vs-*` CSS utility classes, design-token colours `brand`/`success`/`warning`/`danger`/`content`/`surface`/`line` (NOT `primary`/`emerald`/`red`). Admin screens live under `frontend/src/app/features/admin/`, nav is `layout/shell/shell.component.ts`, routes in `app.routes.ts`.

## Working style the user expects
- One coherent module/deliverable at a time; **write the tests**, then verify with the full `pytest` suite + a clean `ng build` before reporting.
- Build what's testable now; **defer anything that needs external infra** and record it in FUTURE_DELIVERABLES.md (the user explicitly wants deferred items revisited, not silently dropped).
- Keep PROJECT_STATUS.md, FUTURE_DELIVERABLES.md, and ROADMAP.md up to date as you go — they are now the persistent memory.
