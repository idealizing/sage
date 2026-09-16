# Sage repository guide

Sage is a Vue 3 + FastAPI modular monolith. It supports multiple accounts, but every account has exactly one personal knowledge collection isolated by `user_id`. Chat, memory, Agent, and MCP all use the same owner identity; there is no selectable tenant or knowledge scope.

## Repository layout

```text
backend/
  migrations/versions/0001_initial.py  Clean-database baseline
  scripts/reset_storage.py             Scoped COS reset, dry-run by default
  scripts/import_personal_database.py  Verified import into a separate database
  src/sage/bootstrap/app.py             FastAPI factory and lifecycle
  src/sage/modules/                     Auth, knowledge, conversations, memory, MCP
  tests/{unit,integration,security}/
frontend/
  src/app/                              Bootstrap, routes, application shell
  src/features/                         Feature API, Pinia state, views, components
  src/shared/                           Typed request layer, UI primitives, tokens
  tests/e2e/                            Critical and reliability Playwright flows
scripts/smoke/                          Deployment smoke checks
docs/deployment-reset.md                Clean deployment runbook
```

## Development

Backend requires Python 3.12 and is managed by `uv`:

```bash
cd backend
uv sync
uv run uvicorn sage.main:app --reload
uv run python -m sage.modules.knowledge.worker
uv run pytest -q
```

Frontend:

```bash
cd frontend
npm install
npm run dev
npm run typecheck
npm run lint
npm run build
npm run test:e2e
```

The Vite application is served from `/sage/` and proxies `/sage/api` to the backend. The UI uses a white/light-gray palette with restrained blue accents, geometric Sage branding, semantic CSS tokens, and has one fluid desktop layout plus one essential narrow-screen sidebar breakpoint.

## Backend boundaries

- Routers handle HTTP validation and response mapping; domain behavior belongs in services.
- Every document, chunk, search-log, chat-session, and Agent query is owner-bound by `user_id` or `owner_user_id`.
- Cross-user resource access returns 404.
- A `Principal` carries the server-resolved user, optional Agent, and request source. Clients and models never choose the owner scope.
- Chat accepts only `message`, `session_id`, and optional `images`. The session ID is a client-supplied UUID and every read/write also binds the authenticated user.
- Sage MCP API keys resolve to the Agent owner. Personal knowledge tools accept only resource/query inputs.

## RAG pipeline

1. `POST /api/v1/knowledge/documents` validates PDF, DOCX, PPTX, TXT, or Markdown and uploads to `rag/{user_id}/{document_id}/{sha256}/{filename}`.
2. Metadata and a pending job are written in a short database transaction. Upload/DB failures use compensating COS deletion.
3. The Worker claims jobs with `FOR UPDATE SKIP LOCKED`, then downloads, parses, chunks, and embeds outside database transactions.
4. Section data, parent/child chunks, the completed revision, and the current revision switch are committed atomically.
5. Retrieval combines pgvector HNSW and Chinese full-text/trigram search with RRF fusion, always filtered by `user_id` and the ready current revision.
6. Chat exposes retrieval as `search_personal_knowledge(query, top_k)` and emits sources in a separate SSE `citations` event.

Do not hold a database transaction open across COS, parser, embedding, or model calls. Do not add broader document formats without updating validation, the parser, dependencies, UI copy, and ingestion tests together.

## Frontend boundaries

- Views assemble features; `api.ts` owns endpoint types; Pinia stores own asynchronous business state; feature components stay presentation-focused.
- Keep TypeScript strict: no broad escape types, silent catches, unchecked response access, or unnecessary assertions.
- Markdown crosses one trusted render boundary: `marked` → registered `highlight.js` languages → `DOMPurify` → `MarkdownRenderer`.
- Components do not manipulate global DOM directly. Focus trapping, Escape handling, body scroll locking, and breakpoints stay in shared composables.
- Use `lucide-vue-next` for functional icons and semantic tokens for color, spacing, elevation, and layering.
- Routes are limited to chat, personal knowledge/document detail, memory, Agent creation/detail, and MCP access.

## Migrations and deployment

`0001_initial.py` is the only active revision and is intended only for an empty database. Never upgrade an older production database in place. To preserve existing accounts and content, follow `docs/deployment-preserving-data.md`: back up, import into a separate database, verify the data and runtime, then switch API/Worker. Keep the original database and COS objects. `docs/deployment-reset.md` is only for intentionally discarding old data.

The reset script may touch only the configured RAG prefix and `uploads/`; it must never delete an entire bucket. Do not execute the confirmed reset as part of automated tests.

## Verification

High-value checks are:

- clean initial migration and one Alembic head;
- cross-user document/retrieval isolation;
- upload → Worker → ready → personal search → citation;
- Agent principal resolves to the owner;
- chat sessions work without external scope parameters;
- frontend typecheck, read-only ESLint, production build, and critical/reliability Playwright flows.

Manual breakpoint matrices and visual snapshot suites are intentionally out of scope.
