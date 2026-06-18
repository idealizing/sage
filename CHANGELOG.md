# Changelog

## 1.0.0-rc.2

### Fixed (P0 production bugs)

- **Worker ingestion now succeeds end-to-end.** Replaced the JSONB-encoded embedding column with pgvector `halfvec(1024)` + HNSW index. Vector search uses the native `<=>` cosine operator instead of `UNNEST(embedding::float[])` (Bug B). `embedding_service.vector_to_db_format()` now writes `[v1,v2,...]` halfvec literals that PostgreSQL accepts directly.
- **`session_id` is now a deterministic UUID5** derived from `(user_id, raw_session_id)`. `f"{user_id}:{raw_session_id}"` composite strings are gone (Bug C). API responses keep returning the raw client-visible session_id; the hash is internal. `citation_service` and `get_session_messages` no longer rely on a string-prefix `startswith` check that was silently dropping every history query.
- **Worker crash on `parent_chunk_id`** — `chunk_service` was emitting literal `"parent_{N}"` strings into a UUID column. Parents are virtual (their content lives in the child's `context_content` field), so `parent_chunk_id` is now always `NULL` on insert.
- **chat_messages schema drift** — production schema has `workspace_id`, `user_id`, and `citations` (`uuid[]`) columns that are `NOT NULL`. `citation_service.save_message` now requires those parameters and inlines the citation chunk_id array; the standalone `citations` table is no longer written from this service.
- **`format_citations_for_response`** returns `List[Dict]` (not `Dict`), and no longer runs N+1 `SELECT filename FROM documents` queries — it batches into a single `WHERE id = ANY(...)`.
- **Memory namespace hijack(运维步骤)** —— rc.1 之前 `agents/memory/tools.py` 把 `DEFAULT_USER_ID = "default"` 硬编码进 namespace,所有 chat 历史记忆都堆在 `memories.user.default`,对真实用户不可见。现已被 per-request 闭包 `create_memory_tools(user_id)` 替代;遗留 default 数据通过新增的手工脚本迁移到目标 user prefix(见 New files / Verified)。

### Fixed (Memory lifecycle subsystem)

- **`MemoryService.search` 大 limit 返空** —— 原 over-fetch 起步是 `limit*2`,当 caller 传 `limit ≥ MAX_SCAN/2 = 100` 时第一轮 `fetch > MAX_SCAN`,while 条件直接 false 跳过,函数返回 `[]`。修:fetch cap 在 `MAX_SCAN`,保证至少跑一轮。
- **`MemoryService.update` 重建 forgotten 记忆的 vector 行** —— `aput` 默认 `index=None` 会触发 langgraph 重 embed,把 `_transition_to_forgotten` 刚硬删的 `store_vectors` 行重建,违反 invariant #1。修:`update()` 拒绝 forgotten(要求先 revive);仅元数据变更走 `_put_metadata_only(index=False)` 不依赖 embedding 服务。
- **`pin_after_revive=True` transitive 失败** —— TTL forgotten 记忆 revive 时若选 pin_after_revive,过期 `expires_at` 仍留在 forget_policy;后续 unpin 触发 `unpin_evaluation` 立刻再次 forgotten。修:`pin_after_revive=True` 隐含 `clear_policy=True`(除非显式传 `new_expires_at`)。
- **`stats` 字符串排序错乱** —— 旧实现用 `min/max(str)` 比较 `created_at`,混合 tz-aware (`+00:00`) 和 naive ISO 时排序错(`'+'` 0x2B < `'0'` 0x30)。修:用 `parse_iso_utc` + `datetime` 比较,损坏 ISO 跳过。
- **`/memory-viz/visualize` 下标错位** —— `_get_vectors` 先按 memories 顺序映射,再 filter 掉 None,导致 `vectors[i]` 不再对应 `memories[i]`,可视化点位错配。修:新 `_get_memory_vector_pairs` 同步过滤 + SQL 加 `(prefix, key)` 复合 WHERE 条件,避免跨 namespace 误读。
- **`/memory-viz/stats` 把 forgotten 计入** —— 旧实现直接扫 store 不过滤 lifecycle。修:复用 `MemoryService.stats()`,自动过滤 forgotten + 触发 lazy transition。
- **`MemoryCreateRequest` 混传 forget_policy + expires_*** —— 旧逻辑 "forget_policy 优先,expires_* 被忽略",用户混传得不到预期结果。修:严格互斥,任意组合传两种参数 → 400。
- **`memory_service.get()` 跳过 lifecycle 检查** —— 历史方法不做 lazy transition,会泄漏 forgotten 记忆。修:deprecated wrapper 改为转发到 `get_active`;所有 REST/chat/MCP 调用方已迁移到 `get_active` / `get_detail` / `get_raw` 三层 API。
- **`api.py:_delete_vector` dead code** —— 旧 helper 用 side-channel `psycopg.AsyncConnection.connect` + `WHERE key = %s`(不带 prefix),跨 namespace 误删风险。已删除,所有 vector 清理统一走 `MemoryService._delete_vector(ns, key)`(`(prefix, key)` 复合条件 + 共享 pool)。

### Fixed (Frontend)

- **登录后旧会话无法加载 (race condition).** `ChatView.onMounted` 与 `AppSidebar.onMounted` 同时执行，ChatView 读取 `?sessionId` 时 `currentWorkspace` 仍为 `null`，直接 return 后无代码重新触发会话恢复。修复：`authStore.login()` 成功后预加载 workspace，确保路由跳转前 `currentWorkspace` 已就绪；ChatView 会话恢复合并为单个 `watch({immediate:true})`。

### Added

- **前端共享组件库**: Alert, Avatar, Badge, Breadcrumb, Button, Card, Checkbox, Divider, Drawer, DropdownMenu, EmptyState, IconButton, Input, KbPicker, LoadingDots, Overlay, Pagination, RadioGroup, Select, Skeleton, Spinner, StatusPill, Switch, Tabs, Tag, Textarea, Tooltip 共 30 个原语组件，统一从 `@/shared/components` 导出。
- **前端共享 composables**: useBreakpoint, useClickOutside, useClipboard, useEscape, useFocusTrap, useMarkdown, useModal, useResizeObserver, useToast，统一从 `@/shared/composables` 导出。
- **前端共享 utils**: error.ts (getApiErrorMessage), format.ts, labels.ts, parse.ts。
- **Chat 子组件**: CitationBlock, MarkdownRenderer, MessageActions。
- **Memory 子组件**: MemoryDetailContent。
- **后端 services**: auth/services/user_service.py, workspaces/services/workspace_service.py, knowledge/services/kb_service.py。
- **Memory 生命周期子系统** —— `MemoryValue` 加 `lifecycle` (active/forgotten) + `forget_policy`(`ForgetPolicyTTL` / `ForgetPolicyGoal` discriminated union)+ `is_pinned` 等字段;5 个新 REST 端点(`POST /memories/{key}/{forget,revive,pin,unpin,complete}`)+ 5 个新 chat/MCP tool(`save_goal_memory`、`mark_memory_completed`、`pin_memory`、`revive_memory`、`save_memory(expires_in_*)`)。三条 invariant 全测试覆盖:① forgotten 不从默认检索路径泄漏 ② 遗忘操作不依赖 embedding 服务 ③ revive 后稳定停留 active。
- **`type='goal'` 第 5 种记忆类型** —— 与 ForgetPolicyGoal 双向绑定(`MemoryValue.model_validator` 强制),用于"任务/计划/提醒"类记忆,完成后调 `mark_memory_completed` 即时移出检索池。
- **前端记忆管理页 lifecycle UI** —— Tabs(活跃/已遗忘/全部)、行级生命周期徽章(TTL 倒计时 / Goal 进度 / 📌钉选 / 已遗忘)、详情抽屉操作按钮(pin/unpin/forget/revive/complete)、revive Modal(TTL 三选一)、stats strip 拆分(active/forgotten/pinned)、新建表单 lifecycle 区(永久/TTL/目标)、forgotten 模式下"语义搜索退化为子串匹配"提示。
- `frontend/eslint.config.js` — flat config for local linting.
- `frontend/public/fonts/` — Commit Mono + General Sans + Fraunces。

### Removed

- `backend/src/sage/core/checkpoint.py` — LangGraph checkpointer 不再使用，会话历史由 `chat_messages` 表管理。
- `frontend/src/features/knowledge/components/KBActionMenu.vue` — 已迁移到 KBCard 内联操作。
- `.claude/sage-screenshot-capability/` — rc.1 截图比对技能，开发期产物，对生产无意义。
- `frontend/*.mjs` (22 个文件) — rc.1 Playwright 探针/截图/断言脚本，硬编码本地路径，已加入 `.gitignore`。
- `backend/src/sage/modules/memory/api.py:_delete_vector` —— legacy side-channel SQL,已被 `MemoryService._delete_vector` 取代。

### Changed

- 后端 auth、workspaces、knowledge_bases API 路由精简重构。
- 前端全局 UI 重构：CSS 变量 token 化、组件原语化、硬编码色值替换。
- `MemoryService.save / update / list_paginated / stats` 全部加 lifecycle 感知:读路径默认仅返 active(`is_active` 兜底过滤 + lazy transition);`list_paginated.lifecycle` 参数支持 `active`/`forgotten`/`all`,后两者下 `query` 退化为内容子串匹配(forgotten 记忆的 vector 已硬删,语义搜索物理上无法命中)。
- `MemoryService.get()` deprecated → 转发到 `get_active`,新增 `get_active` / `get_raw` / `get_detail(include_forgotten)` 三层 API,各自语义独立(默认读 / 内部写路径 / 详情抽屉)。
- `MemoryStatsResponse` 增字段 `active_total` / `forgotten_total` / `pinned_count`,`types` / `sources` 仅统计 active。
- `MemoryCreateRequest._resolve_ttl_input` 严格互斥:`forget_policy` 与 `expires_at` / `expires_in_hours` / `expires_in_days` 不允许同传(任意组合传两种参数 → 400)。
- `MemoryService._delete_vector` SQL 由 `WHERE key = %s` 收紧为 `WHERE prefix = %s AND key = %s`,避免跨 namespace 误删。
- chat agent system prompt 加遗忘条件引导:推荐 LLM 用 `expires_in_days`(相对天数)而非手算 UTC ISO;任务/计划用 `save_goal_memory`;用户表达完成立即调 `mark_memory_completed`。
- CLAUDE.md: 修正 `agents/` 模块描述（目录已在 rc.1 移除）、补充 workspace 加载文档、更新 eslint 状态。
- README.md: 修复损坏的 `[text](artifacts)` 链接。

### Verified

- `scripts/smoke/05_document_upload.sh` → ready in 2 polls.
- `scripts/smoke/06_search.sh` → hybrid search returns results, no `CannotCoerce`.
- `scripts/smoke/07_chat_rag.sh` → 200 OK with citation, answer grounded in the retrieved context.
- `scripts/smoke/08_chat_plain.sh` → unchanged.
- Manual multi-turn: `POST /chat-rag` with raw session_id, then `GET /chat-rag/sessions/{raw_session_id}/messages` returns both the user and assistant messages — UUID5 roundtrip works.
- Worker journal: no SIGBUS / status=138 since restart; no Python tracebacks.
- Memory subsystem: 343 backend unit tests passed (含三条 invariant 针对性覆盖 + REST 端点 + chat tools + 迁移脚本);frontend `vue-tsc --noEmit` 0 errors / `eslint` 0 errors。
- Memory namespace migration(生产数据):`migrate_memory_default_prefix.py --user-id <uuid>` 把 13 行 legacy `memories.user.default` 数据归到目标用户 prefix(0 冲突),迁移后 prefix 分布只剩真实 user_id namespace,`memories.user.default` 已清空。

### New files

- `backend/src/sage/modules/knowledge/services/session_utils.py` — `derive_session_id(user_id, raw_session_id)`.
- `backend/migrations/versions/stage8_rag_pgvector.py` — pgvector migration (extensible for backfill on populated environments).
- `backend/src/sage/modules/memory/_time.py` — UTC ISO helpers(`utc_now_iso` / `parse_iso_utc` / `validate_future_utc` / `in_hours_to_iso` / `in_days_to_iso`),写入边界与读取边界两种语义分开。
- `backend/src/sage/modules/memory/forget_engine.py` — 双函数契约:`is_active(value)` 默认读路径过滤 + `evaluate_forget_reason(value, now)` active 记忆的状态机判定(带 assert 防误用)。
- `backend/scripts/migrate_memory_default_prefix.py` — 手工运行的一次性迁移脚本,把 `memories.user.default` 下的 store/store_vectors 行重新归属到指定 `--user-id`,采用 INSERT-then-DELETE 模式绕开 `store_vectors → store` 的不可 deferrable FK,带 `--dry-run` + 冲突检测。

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
