# Changelog

## 1.0.0-rc.2

### Fixed (P0 production bugs)

- **Worker ingestion now succeeds end-to-end.** Replaced the JSONB-encoded embedding column with pgvector `halfvec(1024)` + HNSW index. Vector search uses the native `<=>` cosine operator instead of `UNNEST(embedding::float[])` (Bug B). `embedding_service.vector_to_db_format()` now writes `[v1,v2,...]` halfvec literals that PostgreSQL accepts directly.
- **`session_id` is now a deterministic UUID5** derived from `(user_id, raw_session_id)`. `f"{user_id}:{raw_session_id}"` composite strings are gone (Bug C). API responses keep returning the raw client-visible session_id; the hash is internal. `citation_service` and `get_session_messages` no longer rely on a string-prefix `startswith` check that was silently dropping every history query.
- **Worker crash on `parent_chunk_id`** — `chunk_service` was emitting literal `"parent_{N}"` strings into a UUID column. Parents are virtual (their content lives in the child's `context_content` field), so `parent_chunk_id` is now always `NULL` on insert.
- **chat_messages schema drift** — production schema has `workspace_id`, `user_id`, and `citations` (`uuid[]`) columns that are `NOT NULL`. `citation_service.save_message` now requires those parameters and inlines the citation chunk_id array; the standalone `citations` table is no longer written from this service.
- **`format_citations_for_response`** returns `List[Dict]` (not `Dict`), and no longer runs N+1 `SELECT filename FROM documents` queries — it batches into a single `WHERE id = ANY(...)`.

### Fixed (Frontend)

- **登录后旧会话无法加载 (race condition).** `ChatView.onMounted` 与 `AppSidebar.onMounted` 同时执行，ChatView 读取 `?sessionId` 时 `currentWorkspace` 仍为 `null`，直接 return 后无代码重新触发会话恢复。修复：`authStore.login()` 成功后预加载 workspace，确保路由跳转前 `currentWorkspace` 已就绪；ChatView 会话恢复合并为单个 `watch({immediate:true})`。

### Added

- **前端共享组件库**: Alert, Avatar, Badge, Breadcrumb, Button, Card, Checkbox, Divider, Drawer, DropdownMenu, EmptyState, IconButton, Input, KbPicker, LoadingDots, Overlay, Pagination, RadioGroup, Select, Skeleton, Spinner, StatusPill, Switch, Tabs, Tag, Textarea, Tooltip 共 30 个原语组件，统一从 `@/shared/components` 导出。
- **前端共享 composables**: useBreakpoint, useClickOutside, useClipboard, useEscape, useFocusTrap, useMarkdown, useModal, useResizeObserver, useToast，统一从 `@/shared/composables` 导出。
- **前端共享 utils**: error.ts (getApiErrorMessage), format.ts, labels.ts, parse.ts。
- **Chat 子组件**: CitationBlock, MarkdownRenderer, MessageActions。
- **Memory 子组件**: MemoryDetailContent。
- **后端 services**: auth/services/user_service.py, workspaces/services/workspace_service.py, knowledge/services/kb_service.py。
- `frontend/eslint.config.js` — flat config for local linting.
- `frontend/public/fonts/` — Commit Mono + General Sans + Fraunces。

### Removed

- `backend/src/sage/core/checkpoint.py` — LangGraph checkpointer 不再使用，会话历史由 `chat_messages` 表管理。
- `frontend/src/features/knowledge/components/KBActionMenu.vue` — 已迁移到 KBCard 内联操作。
- `.claude/sage-screenshot-capability/` — rc.1 截图比对技能，开发期产物，对生产无意义。
- `frontend/*.mjs` (22 个文件) — rc.1 Playwright 探针/截图/断言脚本，硬编码本地路径，已加入 `.gitignore`。

### Changed

- 后端 auth、workspaces、knowledge_bases API 路由精简重构。
- 前端全局 UI 重构：CSS 变量 token 化、组件原语化、硬编码色值替换。
- CLAUDE.md: 修正 `agents/` 模块描述（目录已在 rc.1 移除）、补充 workspace 加载文档、更新 eslint 状态。
- README.md: 修复损坏的 `[text](artifacts)` 链接。

### Verified

- `scripts/smoke/05_document_upload.sh` → ready in 2 polls.
- `scripts/smoke/06_search.sh` → hybrid search returns results, no `CannotCoerce`.
- `scripts/smoke/07_chat_rag.sh` → 200 OK with citation, answer grounded in the retrieved context.
- `scripts/smoke/08_chat_plain.sh` → unchanged.
- Manual multi-turn: `POST /chat-rag` with raw session_id, then `GET /chat-rag/sessions/{raw_session_id}/messages` returns both the user and assistant messages — UUID5 roundtrip works.
- Worker journal: no SIGBUS / status=138 since restart; no Python tracebacks.

### New files

- `backend/src/sage/modules/knowledge/services/session_utils.py` — `derive_session_id(user_id, raw_session_id)`.
- `backend/migrations/versions/stage8_rag_pgvector.py` — pgvector migration (extensible for backfill on populated environments).

## 1.0.0-rc.1

- Reorganized the backend as a `src/sage` modular monolith.
- Reorganized the frontend around `app`, `shared`, and business features.
- Removed legacy local RAG routes and duplicated RAG implementations.
- Separated runtime data, deployment assets, tests, and documentation from source code.
- Made external MCP services optional integrations.

### Known limitations (-> 1.0.0-rc.2)

- 8 of 41 OpenAPI paths exercised by tiered smoke tests; full integration coverage lands in rc.2 (see `scripts/smoke/COVERAGE.md`). Tier 1 (read-only) passes end-to-end; Tier 2 (acceptance) exposes three production bugs that block tagging the full pipeline as smoke-green (see Bugs Discovered below).
- `sage-api` listens on `0.0.0.0:8888`; only reverse-proxied traffic is supported today. The Docker `blog-nginx` container lives on a different Docker network (`172.23.0.0/16`) than the host bridge (`172.17.0.0/16`), so binding to `127.0.0.1` would 502 the production. See `docs/operations/firewall.md` for the short-term mitigation and the long-term containerisation plan.
- Frontend vendor chunk split is partial (`vue-vendor` + `ui-vendor`); revisit once feature inventory is stable.
- No CI lint enforcement (Ruff, Pyright, ESLint) yet; config files are absent from the repository.
- No Pydantic-settings startup validation: missing `DATABASE_URL` and friends fail at first query, not at boot.
- No `WatchdogSec=` on `sage-worker.service`; its only failure signal is the absence of progress in PostgreSQL.
- No documented backup/restore runbook for PostgreSQL or COS.

### Bugs discovered by smoke (post-rc.1 scope, all in 1.0.0-rc.2)

These three are surfaced by `scripts/smoke/05_document_upload.sh`, `06_search.sh`, and `07_chat_rag.sh`. They are real production issues, not test harness problems.

1. **Worker SIGBUS crash (`backend/src/sage/modules/knowledge/worker.py`)**: the worker process exits with `status=138` (signal 10, SIGBUS) after running for ~3 minutes on a freshly uploaded document. The journal shows no Python traceback, only the systemd exit. Restart (`RestartSec=5`) brings it back. Symptom: documents stuck in `chunking` status; smoke `05_document_upload.sh` times out at 60s. Root cause unknown; needs a coredump and gdb backtrace, or `py-spy dump` on the running process.
2. **`hybrid_retrieval` SQL cast mismatch (`backend/src/sage/modules/knowledge/services/hybrid_retrieval.py:146`)**: query uses `embedding::float[]` but the column is `JSONB` (declared in `migrations/versions/2fd9fffa9f16_create_auth_and_workspace_tables.py:183`). Result: `psycopg.errors.CannotCoerce: cannot cast type jsonb to double precision[]` on every search and chat-rag call. Fix is to either change the column to `double precision[]` (preferred; matches `embedding_service.vector_to_db_format` which calls `json.dumps(vector)` — i.e. the value is always a JSON string, not a real array) or rewrite the query to `embedding::jsonb -> '$' ? (@.embed)` style access.
3. **`rag_api.py:75` session_id composite breaks UUID column**: the code does `session_id = f"{user_id}:{raw_session_id}"` and passes that to a column typed `UUID`. When `raw_session_id` is not UUID-shaped (e.g. `rag-$TS`), PostgreSQL rejects it with `invalid input syntax for type uuid`. Fix is to use a separate `chat_sessions` table where the composite is stored as TEXT, or hash the composite into a deterministic UUID5.

### Cleanup performed for rc.1

- Deleted orphan unit `/etc/systemd/system/sage-backend.service` (disabled, pointed at the old `main:app` import path).
- Renamed `/etc/systemd/system/sage-mcp.service` to `/etc/systemd/system/blog-mcp.service` and updated its `Description` (the unit runs the personal-blog MCP on port 8765, not a Sage service).
- Stopped the transient `sage-frontend-dev.service` (Vite dev server on port 5173); production is now served by Docker `blog-nginx` from the bind-mounted `frontend/dist/`.
