# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Sage

Sage is a Vue 3 + FastAPI AI assistant organized as a modular monolith (ADR 0001). It bundles auth, workspaces, knowledge bases (RAG), agents, chat, memory, and an optional MCP server in one deployable. The frontend mirrors business capabilities under `features` and keeps framework bootstrap in `app`.

The repo is on `release/1.0.0-rc.1` / targeting `master`. The current in-progress release notes are in `CHANGELOG.md` — read it before large changes; the rc.1 → rc.2 cycle shipped three production fixes (pgvector migration, UUID5 session id, parent_chunk_id NULL) that downstream code now assumes.

## Repository layout

```
backend/                   FastAPI app installed from src/sage (uv-managed)
  pyproject.toml           Dependencies + tool config (pytest markers, uv index)
  uv.lock                  Pinned lockfile; uses Tsinghua PyPI mirror
  alembic.ini              Alembic config; script_location = migrations
  migrations/versions/     Numbered (2fd9fffa9f16_…, stage4_…stage11_…)
  src/sage/                Installed Python package
    main.py                ASGI entrypoint: `from sage.bootstrap.app import app`
    bootstrap/app.py       FastAPI factory + lifespan (DB pool, MCP, memory)
    core/                  Cross-module infra: settings, database pool, middleware
    integrations/          External clients (oss/, storage/COS)
    modules/               Business modules (auth, workspaces, knowledge, conversations, agents, memory, mcp, mcp_server)
  tests/{unit,integration,security}/
frontend/                  Vue 3 SPA, Vite-built, base path /sage/
  package.json             Scripts: dev, dev:prod, build, build:test, typecheck, lint, test:e2e
  vite.config.ts           /sage base, manualChunks for vue-vendor + ui-vendor, dev proxy → 8888
  playwright.config.js     Playwright e2e on 127.0.0.1:5174, auto-spawns dev server
  src/
    app/                   Bootstrap: main.ts, App.vue, layouts/AppLayout.vue, router/{index.ts,guards.ts}
    shared/                Cross-feature infra: request/, api/, components/, composables/, styles/
    features/<domain>/     Each = api.ts + store.ts (Pinia) + views + components/
  tests/e2e/               Playwright specs (test-auth.spec.js)
deploy/systemd/            sage-api.service, sage-worker.service — production units
docs/                      adr/, architecture/, operations/, archive/
scripts/                   start.sh / stop.sh / smoke/ (tiered smoke runner)
performance/               httpx/SSE load-test scripts + isolation checks
artifacts/screenshots/     One-off dev artefacts from the rc.1 redesign
```

## Development

Backend (Python ≥3.12, managed by `uv`):

```bash
# install (uses Tsinghua mirror configured in pyproject.toml)
cd backend && uv sync
# run API with reload
uv run --project backend uvicorn sage.main:app --reload
# run the worker separately (it polls rag_jobs)
uv run --project backend python -m sage.modules.knowledge.worker
# alembic
uv run --project backend alembic upgrade head
uv run --project backend alembic revision -m "stage12_…"
```

Frontend (Node, npm):

```bash
cd frontend && npm install
npm run dev          # vite dev, port 5173, /sage/api proxied → 8888
npm run dev:prod     # dev server but with prod env vars
npm run build        # prod build → frontend/dist/
npm run build:test   # test env build
npm run typecheck    # vue-tsc --noEmit
npm run lint         # eslint . --fix
npm run test:e2e     # playwright (auto-spawns dev on 5174)
```

Run a single backend test:

```bash
uv run --project backend pytest backend/tests/unit/test_memory_service.py -x
uv run --project backend pytest backend/tests/unit -k "principal" -x
```

Copy env templates before first run: `cp backend/.env.example backend/.env` and `cp frontend/.env.example frontend/.env` (only needed for overrides). Production reads `/etc/sage/sage.env`.

Smoke tests (against running API):

```bash
./scripts/smoke/run.sh              # Tier 1 read-only
./scripts/smoke/run.sh acceptance   # + Tier 2 (creates WS/KB/doc, cleans up)
./scripts/smoke/run.sh destructive  # + Tier 3 (COS, MCP, real LLM — opt-in)
```

## Backend architecture

The `sage` package is installed from `src/`. Imports across modules use the installed package name (`from sage.modules.auth import …`), not relative paths into `src/`. Runtime data lives outside the source tree (`SAGE_DATA_DIR`, default `/var/lib/sage`).

**`sage.core`** — shared infrastructure:
- `settings.py` — single `Settings` class, reads `.env` at process start; every module imports `from sage.core.settings import settings`. No Pydantic-settings validation — missing env vars fail at first query.
- `database.py` — single `psycopg_pool.AsyncConnectionPool` opened in the lifespan. All DB access uses `async with pool.connection() as conn:` and `autocommit=True`.
- `middleware.py` — `SecurityMiddleware` (per-IP rate limit, security headers) and `RequestLoggingMiddleware`.

**`sage.integrations`** — external clients. `storage/cos.py` is the COS wrapper used by the worker; `oss/api.py` exposes signed-URL upload endpoints.

**`sage.modules.<domain>`** — each module owns its `*_api.py` router, Pydantic schemas, and (where relevant) `services/` directory:
- `auth/` — JWT (HS256, access+refresh), bcrypt passwords, `get_current_user` / `get_current_principal` / `OptionalAuth` deps in `dependencies.py`.
- `workspaces/` — multi-tenant workspace + membership.
- `knowledge/` — KBs, documents, search, statistics, ingestion worker. See "RAG pipeline" below.
- `conversations/` — unified chat endpoint (`POST /api/v1/chat/completions/stream` SSE), session/message persistence in `message_store.py`, RAG exposed as an Agent tool (`rag_tool.py`) so the model can opt in.
- Agent definitions are consumed by `conversations/` and `mcp_server/`; no standalone `modules/agents/` (removed in rc.1).
- `memory/` — long-term memory store, **per-user namespace** (`("memories", "user", user_id)` — agent-bound calls use the bound user, not the agent). rc.2 added a lifecycle state machine: `lifecycle: active|forgotten` + discriminated `forget_policy` (TTL / Goal) + `is_pinned`; soft-mark kv + hard-delete vector + revivable. Three invariants (see `plans/misty-mapping-star.md`): forgotten never leaks from default reads / forget operations don't depend on embedding service / revive must not immediately re-forget. `MemoryService` exposes three-layer get (`get_active` / `get_raw` / `get_detail`) — REST/chat/MCP all go through `get_active`; never call the deprecated `get()` (it logs a warning and forwards). Vector cleanup is `DELETE FROM store_vectors WHERE prefix = %s AND key = %s` — the FK to `store` is non-deferrable, so the migration script `backend/scripts/migrate_memory_default_prefix.py` uses INSERT-then-DELETE rather than `UPDATE prefix`.
- `mcp/` — external MCP client: `mcp_config.py` (storage), `mcp_manager.py` (lifecycle), `servers_api.py` (admin CRUD), `security_api.py`.
- `mcp_server/` — Sage's own MCP server (FastMCP) mounted at `/mcp` on the FastAPI root. Bearer tokens use the `sage_` prefix.

`bootstrap/app.py` wires routers under `/api/v1`. Notable mounts:
- `chat_router` → `/api/v1/chat`
- `oss_router` → `/api/v1/oss`
- `search_router` + `statistics_router` → `/api/v1/rag`
- All others → `/api/v1` (auth, workspaces, knowledge-bases, documents, sessions, mcp, memory, sage-mcp)
- MCP sub-app mounted at root → streamable-HTTP at `/mcp`

**RAG pipeline** (`modules/knowledge/`):
1. Upload via `documents_api.py` → file lands in COS, row written to `documents`, `document_revisions`, and a `rag_jobs` row (`status='pending'`).
2. `worker.py` polls `rag_jobs FOR UPDATE SKIP LOCKED`, claims with `locked_by`/`locked_until`, sets `status='running'`.
3. Stages (recorded in `documents.status` and `rag_jobs.current_stage`): `parsing` (parser_service: PDF/DOCX/PPTX) → `chunking` (chunk_service, parent + child sizes from settings) → `embedding` (embedding_service) → `ready`.
4. `hybrid_retrieval.py` does vector + fulltext search fused with RRF; `knowledge_service.py` and `rag_tool.py` wrap it for KB-scope-aware callers.
5. Vectors are stored in pgvector `halfvec(1024)` (migration `stage8_rag_pgvector.py`); cosine distance uses the native `<=>` operator. `embedding_service.vector_to_db_format()` writes `[v1,v2,…]` halfvec literals.

**Session ID handling**: every chat persists with `chat_messages.session_id` typed UUID. The DB value is a deterministic UUID5 of `(user_id, raw_session_id)` via `services/session_utils.py: derive_session_id`. The API still returns the raw `session_id` to the client. **Do not** reintroduce `f"{user_id}:{raw_session_id}"` composites — that was the Bug C root cause and the rc.1 → rc.2 fix.

**Permissions / Principal**: `knowledge/services/principal.py` defines `Principal` (user_id + agent_id + source). `permission_service.resolve_kb_scope(principal, kb_id)` is the single check before KB reads. Build a Principal at the API boundary (`auth.dependencies.get_current_principal`); inside the chat endpoint override `source='chat'` so search-log analytics distinguish chat-initiated from web-initiated calls.

## Frontend architecture

Vite project with `base: '/sage/'`. The dev proxy strips `/sage/api` and forwards to `VITE_API_BASE_URL` (default `http://localhost:8888`). Vendor chunks are pre-split into `vue-vendor` and `ui-vendor` via `manualChunks`.

**`src/app/`** — bootstrap only:
- `main.ts` creates app + Pinia, calls `auth.checkAuth()` *before* installing the router so the first `beforeEach` sees a settled `isAuthenticated` (no flash of `/login` on reload). If already authenticated, preloads workspaces so `AppSidebar` can immediately fetch sessions. For the cold-start→login path, `authStore.login()` loads workspaces after authentication (see `features/auth/store.ts`).
- `App.vue` chooses between `AppLayout` and bare `<router-view>` based on `route.name === 'login'`.
- `router/index.ts` — all routes. Routes marked `meta.requiresWorkspaceAdmin: true` are checked in `router/guards.ts` (redirects to `/agents?denied=1` if the user's workspace role isn't owner/admin).

**`src/shared/`** — used by ≥2 features:
- `request/` — axios instance with `/sage/api/v1` base, 60 s timeout, `withCredentials: true`, JWT injected from localStorage. `ApiError` is thrown on failure. 401 refresh is intentionally disabled (see `request/index.ts:23`).
- `components/` — `AppHeader`, `AppSidebar`, `Alert`, `Modal`, `Toast` (provided/injected from `App.vue`).
- `composables/useTheme.ts` — dark/light theme.
- `api/oss.ts` — shared OSS upload helper.

**`src/features/<domain>/`** — each domain follows the same shape:
- `api.ts` — typed wrappers around `request<T>`; one function per endpoint.
- `store.ts` — Pinia composition store. Single store id per feature (e.g. `'knowledge'`).
- `*View.vue` — page components mounted by the router.
- `components/` — feature-private components only.

When a feature needs cross-feature state (e.g. `router/guards.ts` reading the workspace), it imports another feature's store directly. This is the established pattern; no separate "global" feature folder.

Document statuses in the UI (`features/knowledge/store.ts`): the worker emits `uploading → queued → parsing → chunking → embedding → ready | failed | deleted`. The legacy `'processing'` label is no longer used in predicates. Use `PENDING_STATUSES` / `READY_STATUSES` / `FAILED_STATUSES` rather than inline string arrays.

## Migrations

Alembic migrations live in `backend/migrations/versions/`. The revision history starts at `2fd9fffa9f16_create_auth_and_workspace_tables.py` and progresses through `stage4` (fulltext) → `stage5` (chat_citations) → `stage7` (audit_security) → `stage8` (rag_pgvector) → `stage9` (chat_messages_unify) → `stage10` (agents_and_audit) → `stage11` (kb_documents_partial_index). New ones are named `stage<N>_<slug>.py`. Always run `alembic upgrade head` against a clean DB before booting the worker; the worker assumes pgvector is loaded.

## Production deployment

systemd-first (`deploy/systemd/`):
- `sage-api.service` runs `uvicorn sage.main:app --host 0.0.0.0 --port 8888`. Listens on every interface — see `docs/operations/firewall.md` for the rc.1 reason and the rc.2 containerization plan.
- `sage-worker.service` runs `python -m sage.modules.knowledge.worker`. No `WatchdogSec=` is configured (current rc.1 limitation; failure shows as no progress in `rag_jobs`, not a watchdog reset).

Both units: `User=ubuntu`, `WorkingDirectory=/data/sage/backend`, `EnvironmentFile=-/etc/sage/sage.env`, `Restart=always`, `StateDirectory=sage` (writes runtime state under `/var/lib/sage`).

Use `scripts/start.sh` / `scripts/stop.sh` on the host to manage both units together.

## Things to watch for

- **`uv` mirror**: `pyproject.toml` sets `default = true` to the Tsinghua PyPI mirror. If you're behind a firewall that blocks it, unset the `[[tool.uv.index]]` block before `uv sync`.
- **Authentication on the unified chat endpoint**: the chat endpoint overrides the dependency's `source='chat'` when building the Principal (see `modules/conversations/api.py`'s docstring). Don't copy the default `get_current_principal` dependency there — you'll lose the source distinction in `rag_search_logs`.
- **JWT cookie vs header**: `get_current_user` accepts both `Authorization: Bearer …` and the `access_token` cookie. Frontend axios sends the header from localStorage; the cookie is for SSR/server-rendered scenarios that aren't currently used.
- **`cos-python-sdk-v5` is async-only**; the worker awaits `cos_storage.download_bytes(...)` and `cos_storage.delete(...)`. Don't wrap those in `asyncio.run` or you'll deadlock under load.
- **`embedding_service.vector_to_db_format`** writes pgvector halfvec literals like `[0.1,0.2,…]`. If you change the format, also change `worker.py`'s `INSERT INTO rag_chunks_new (… embedding …)` SQL parameter — the value goes through psycopg's parameter substitution, not a string-concat into SQL.
- **No CI lint enforcement**: ruff/pyright configs are not in the repo. `frontend/eslint.config.js` exists for local use. `npm run lint` and `npm run typecheck` are the only automated checks; both are local-only.