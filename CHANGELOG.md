# Changelog

## Unreleased — Personal knowledge release

### Changed

- Improved token renewal, account cache isolation, SSE completion/cancellation, chat scrolling, and out-of-order list requests.
- Reduced repeated Markdown language detection and session-title query allocations; defaulted short-query tokenization to a single process.
- Added 10 frontend reliability regressions and 9 backend chat/auth lifecycle tests (13 frontend / 252 backend tests passed).

- Replaced selectable tenant and collection scopes with one `user_id`-isolated personal knowledge collection per account.
- Replaced the Alembic chain with a clean `0001_initial` migration for a new empty PostgreSQL database.
- Consolidated document APIs under `/api/v1/knowledge` and chat input to `message`, `session_id`, and optional `images`.
- Bound document, retrieval, session, Agent, MCP, memory, audit, and citation operations to the server-resolved owner.
- Kept asynchronous parsing, structure-aware parent-context/child chunks, batch embeddings, pgvector and full-text retrieval, RRF fusion, and SSE citations.
- Limited document ingestion to PDF, DOCX, PPTX, TXT, and Markdown.
- Rebuilt the Vue application as a minimal white/light-gray shell with restrained blue accents and geometric Sage branding with chat, personal knowledge, memory, and Agent/MCP entry points.
- Compacted the shell, pages, forms, tables, drawers, and chat composer while retaining only action, status, error, and destructive-operation guidance.
- Reduced the knowledge UI to upload, search, and a single document list; reduced memory management to status, search, content, and lifecycle actions.
- Reduced Modal and Toast to focused, lazily resolved APIs and moved memory recovery into its owning detail drawer.
- Reduced responsive behavior to one fluid layout and one essential narrow-screen sidebar breakpoint.
- Unified login, navigation, chat composer, document lists, memory cards, and Agent cards; simplified headings and empty states, with visible blue focus rings and reduced-motion support.
- Prevented Enter from sending a message while a Chinese IME composition is active.

### Added

- Separate-database deployment import that preserves accounts, documents, chat
  citations, memories and Agent keys, with transactional dry-run and field-level verification.
- Deployment smoke checks for the personal document route and current chat contract.
- Safe COS reset script with dry-run default and explicit `RESET-SAGE` confirmation.
- Clean-database deployment runbook.
- Owner-scoped document and Agent services plus request-scoped chat orchestration.
- MCP management unlock flow that keeps the admin credential in memory only.
- Three critical Playwright flows: authentication, document upload, and streaming chat with citations.

### Removed

- Legacy tenant/collection tables, APIs, stores, selectors, permission tabs, and runtime scope fields.
- Knowledge test panels, membership/settings views, memory distribution visualizations, duplicate MCP page and unused UI primitives.
- Knowledge summary/filter panels, memory type/source/confidence filters, and technical memory metadata from the main UI.
- Unsupported DOC, PPT, XLS/XLSX, CSV, HTML, and JSON ingestion paths.
- Duplicate COS clients and unused `langchain-postgres`, `numpy`, and frontend `nanoid` dependencies.

### Verified

- Backend: 243 tests passed; the clean migration was also applied to a new PostgreSQL database.
- Frontend: TypeScript check, read-only ESLint, and production build passed.
- Playwright: all 3 critical flows passed with a single default viewport.
- Runtime source scan contains no legacy scope identifiers.

Existing data can be retained through `docs/deployment-preserving-data.md`.
Use `docs/deployment-reset.md` only when old data is intentionally discarded;
never run the confirmed storage reset as part of automated tests.

### Fixed

- Alembic now selects the installed psycopg 3 driver for PostgreSQL connections.
- Embedding requests send the configured dimensions instead of accepting a
  provider's incompatible default vector size.
- Production MCP routing strips `/sage` before forwarding to the backend `/mcp` endpoint.
