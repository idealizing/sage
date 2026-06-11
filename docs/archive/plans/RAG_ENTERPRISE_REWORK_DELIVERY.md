# Sage 企业级 RAG 返工交付文档

> 执行对象：GLM 5.1  
> 项目目录：`/data/sage`  
> 当前分支：`master`  
> 返工基线：`40eeb3c feat(rag): 阶段7 - 安全、监控与发布`  
> 文档目标：将当前 RAG 功能骨架修复为可迁移、可启动、权限隔离正确、核心链路可验证的企业级知识库系统。

## 1. 执行要求

本次任务是对现有 7 个阶段实现进行系统返工，不是继续堆叠新功能。

执行期间必须遵守以下要求：

1. 先修复阻断问题，再处理优化项。
2. 不得直接在现有业务数据库执行未经验证的迁移。
3. 所有迁移必须先在新建的一次性 PostgreSQL 数据库中从空库执行成功。
4. 不得通过捕获异常、返回空结果或零向量掩盖失败。
5. 不得削弱权限检查以让测试通过。
6. 不得把真实密码、Token、API Key、COS 凭证或数据库 URL 提交到 Git。
7. 不得删除或覆盖当前仓库中与本次任务无关的用户修改。
8. 每完成一个阶段必须运行该阶段测试并提交独立 Git commit。
9. 在所有验收门槛通过前，不得声称“全部完成”，不得推送到远端 `master`。
10. 最终必须提供命令输出、测试结果、迁移结果和剩余风险，不能只提供文件清单。

## 2. 当前验收结论

当前实现包含大量新增代码，但尚不可部署。

已确认的基线结果：

| 检查项 | 当前结果 |
|---|---|
| Python 静态编译 | 通过 |
| `import main` | 导入成功，但 `main.app` 为 `None` |
| 空库执行 `alembic upgrade head` | 失败，缺少 `pg_trgm` |
| `uv lock --check` | 失败，锁文件未同步 |
| 自动化测试 | 未发现测试文件，环境未安装 `pytest` |
| Git 工作区 | 当前干净 |
| 远端状态 | 本地比 `origin/master` 超前 7 个提交，尚未推送 |

## 3. 已知阻断问题

以下问题必须全部解决。

### 3.1 应用启动阻断

- `backend/main.py` 中 `create_app()` 缺少 `return app`。
- `main.app` 当前为 `None`，ASGI 服务无法正常启动。
- 静态文件路径依赖启动目录，应改为基于文件位置的绝对路径。
- 启动过程不应因为未使用的可选服务配置缺失而在 import 阶段崩溃。

### 3.2 数据库迁移与模型冲突

- Phase 4 使用 `gin_trgm_ops`，但迁移未创建 `pg_trgm` 扩展。
- `rag_chunks_new.embedding` 被定义为 `JSONB`，检索代码却使用 pgvector `<=>` 运算符。
- ORM 使用 `rag_chunks`，迁移及新服务使用 `rag_chunks_new`。
- 初始迁移已经创建 `chat_messages`、`citations`、`audit_events`。
- Phase 5 和 Phase 7 使用 `CREATE TABLE IF NOT EXISTS` 定义另一套字段，实际不会修改已存在表。
- ORM、迁移、SQL 服务三者字段定义不一致。
- `backend/alembic.ini` 包含明文数据库账号密码。
- `.env.example`、Alembic、数据库连接代码使用不同环境变量约定。

### 3.3 权限与租户隔离

- `get_user_workspace_role()` SQL 参数顺序错误。
- 普通 workspace member 会被错误授予工作空间内全部知识库的访问权。
- `rag/tools_v2.py` 接受模型提供的任意知识库 ID，没有用户身份上下文和权限校验。
- `get_chunk_by_id` 可按任意 chunk ID 跨租户读取内容。
- 会话消息查询仅按 `session_id` 查询，没有校验会话所有者或 workspace。
- 文档删除、重建索引、下载 URL 接口将 `document_id` 当作 `knowledge_base_id` 做权限校验。
- 旧版无租户隔离的 RAG、会话、聊天接口仍被主应用挂载，可能绕过新权限体系。

### 3.4 文档生命周期

- 上传接口一次性读取完整文件，不是真正的流式上传。
- 插入 `documents` 时遗漏必填 `storage_key`，上传流程会在上传 COS 前失败。
- 异常处理使用不存在的 `status.HTTP_500_DETAIL`。
- COS SDK 是同步调用，直接放在 async 方法中会阻塞事件循环。
- `upload_stream()` 实际将所有块收集到内存。
- `.env.example` 使用 `COS_BUCKET_NAME`，代码读取 `COS_BUCKET`。
- 删除任务只更新状态和删除 COS 文件，没有可靠清理关联内容。
- Worker 没有锁续期，长任务可能被重复领取。
- Worker 在数据库连接上下文中执行外部 Embedding 请求，长期占用连接。

### 3.5 检索与 Embedding

- 向量列类型与查询运算符不匹配。
- Embedding API 失败时返回零向量，并继续将文档标记为 ready。
- 向量检索和全文检索实际上顺序执行。
- 当前全文检索注释、分词行为和实际 SQL 不一致。
- RRF 后所有结果都变成 `hybrid`，后续加权逻辑失去原始向量与文本分数。
- 没有检索质量评估数据集、指标和回归测试。

### 3.6 Chat-RAG、Agent 与引用

- Chat-RAG 每次强制检索，不是 Agent 根据问题自主选择工具。
- 新版 `RAG_TOOLS_V2` 没有接入现有 Agent，Agent 仍加载旧版 `rag.tools.RAG_TOOLS`。
- 客户端可提交任意 `system_prompt` 覆盖服务端提示词。
- Chat-RAG 新建 LLM 时没有复用项目统一模型配置。
- 消息和引用写入 SQL 与真实迁移表结构不一致。
- 会话消息读取没有所属用户权限校验。
- 流式接口将内部异常文本直接返回客户端。
- Agent 工具返回拼接后的 Markdown 字符串，不利于可靠引用和结构化审计。

### 3.7 认证、安全与发布

- JWT Secret 缺失时随机生成，导致重启或多实例之间 Token 失效。
- `.env.example` 中 JWT 过期时间变量名与代码读取变量名不一致。
- Refresh Token 写入 HttpOnly Cookie，但刷新接口只读取请求体。
- Logout 仅清 Cookie，没有撤销数据库中的 Refresh Token。
- CORS 使用 `allow_origins=["*"]` 与 `allow_credentials=True`。
- 限流仅使用进程内字典，不支持多实例，也缺少容量控制。
- 审计日志服务与数据库表结构不一致。
- 缺少测试、CI、部署前检查和回滚验证。

## 4. 目标架构与强制约定

返工时必须先确定唯一的数据模型和服务边界。不得保留两套并行但不兼容的企业 RAG 实现。

### 4.1 唯一数据表约定

建议使用以下表名作为唯一正式模型：

| 领域 | 正式表 |
|---|---|
| 用户与权限 | `users`, `refresh_tokens`, `workspaces`, `workspace_members`, `knowledge_bases`, `knowledge_base_members` |
| 文档 | `documents`, `document_revisions`, `document_sections` |
| RAG | `rag_chunks`, `rag_jobs`, `rag_search_logs` |
| 对话与引用 | `chat_sessions`, `chat_messages`, `citations` |
| 安全 | `audit_events` |

要求：

- 删除 `rag_chunks` 与 `rag_chunks_new` 双轨状态。
- 如果选择保留 `rag_chunks_new`，必须重命名为正式名称或全项目统一使用该名称。
- ORM、Alembic、原生 SQL、测试 fixture 必须完全一致。

### 4.2 向量字段约定

- 使用 PostgreSQL `vector` 扩展和 pgvector 类型。
- embedding 维度由配置明确指定，迁移中必须固定或采用经验证的可变方案。
- 禁止使用 JSONB 模拟 pgvector 后继续调用 `<=>`。
- 必须创建与距离函数匹配的向量索引。
- Embedding API 失败、维度错误、返回数量错误时，任务必须失败并可重试。

### 4.3 权限约定

权限必须在服务端根据已认证用户身份计算，不允许信任模型或客户端传入的权限范围。

角色规则：

| 角色 | workspace | knowledge base |
|---|---|---|
| workspace owner/admin | 可管理 workspace，并访问其全部知识库 |
| workspace member | 仅可访问显式授权的知识库 |
| KB owner/editor | 可上传、删除、重建文档 |
| KB viewer | 仅可查看和检索 |

所有通过 `knowledge_base_id`、`document_id`、`chunk_id`、`session_id` 访问数据的接口和 Agent 工具，都必须执行权限校验。

### 4.4 文档状态约定

建议状态流转：

```text
uploading -> uploaded -> queued -> parsing -> chunking -> embedding -> ready
                                                    \-> failed
ready -> deleting -> deleted
ready -> reindexing -> ready
```

要求：

- 状态转换必须由明确服务管理。
- 上传失败不得留下不可恢复的半成品记录。
- 重试必须幂等。
- 同一 revision 重复处理不得产生重复 chunk。
- 删除必须明确软删除、硬删除和 COS 清理策略。

### 4.5 Agent 工具约定

Agent 工具必须由应用注入认证上下文和允许访问的知识库范围。

工具返回值应为结构化对象，至少包含：

```json
{
  "query": "用户问题",
  "results": [
    {
      "chunk_id": "uuid",
      "document_id": "uuid",
      "knowledge_base_id": "uuid",
      "filename": "example.pdf",
      "content": "片段内容",
      "page_start": 1,
      "page_end": 1,
      "vector_score": 0.8,
      "text_score": 0.5,
      "rrf_score": 0.03
    }
  ]
}
```

模型不得通过自行构造 ID 绕过权限范围。

## 5. 返工实施阶段

## Phase R0：建立测试与安全基线

### 任务

1. 新增测试依赖和测试目录。
2. 更新并提交 `uv.lock`。
3. 移除 `alembic.ini` 中的真实数据库凭证。
4. 统一 `.env.example`、数据库连接、Alembic、JWT、COS 的变量名称。
5. 新增配置校验模块：
   - 生产环境关键 Secret 缺失时启动失败。
   - 开发环境可选服务允许延迟初始化。
6. 新增最小 CI 或本地验证脚本。

### 必须新增的测试

- 配置变量名称一致性测试。
- `main.app` 是 FastAPI 实例的导入测试。
- 敏感信息 Git 扫描测试或脚本。

### 验收

```bash
cd /data/sage/backend
uv lock --check
uv run pytest -q
uv run python -c "from fastapi import FastAPI; import main; assert isinstance(main.app, FastAPI)"
cd /data/sage
git diff --check
```

## Phase R1：重建一致的数据模型与迁移链

### 任务

1. 确定正式表名，消除 `rag_chunks` / `rag_chunks_new` 双轨。
2. 统一 ORM、迁移、服务 SQL 字段。
3. 在迁移中显式创建：
   - `vector`
   - `pg_trgm`
4. 将 embedding 改为真正的 pgvector 类型。
5. 正确创建全文检索和向量索引。
6. 重建 `chat_sessions`、`chat_messages`、`citations`、`audit_events` 的唯一正式结构。
7. 禁止使用 `CREATE TABLE IF NOT EXISTS` 掩盖结构冲突。
8. 确保 downgrade 可执行，或明确不可逆迁移策略。
9. 为已有开发数据库提供明确迁移策略；如需重建，必须在文档中声明。

### 必须新增的测试

- 空库 `upgrade head`。
- `downgrade base` 后再次 `upgrade head`。
- SQLAlchemy metadata 与数据库结构差异检查。
- 关键表列和索引存在性测试。
- pgvector 相似度查询测试。
- 中文 trigram 或全文检索测试。

### 验收

在一次性数据库运行：

```bash
alembic upgrade head
alembic current
alembic downgrade base
alembic upgrade head
```

必须无异常，并输出最终 revision。

## Phase R2：修复认证、RBAC 与租户隔离

### 任务

1. 修复 workspace role SQL 参数顺序。
2. 修复普通 member 被授予所有知识库访问权的问题。
3. 建立统一权限服务，禁止各 API 自行拼装不一致的检查。
4. 所有文档操作先从文档查询真实 `knowledge_base_id`，再鉴权。
5. 所有 chunk 读取必须通过 chunk -> KB -> workspace 链路鉴权。
6. 所有会话读取必须验证 session 所属用户或 workspace。
7. 检查旧版 RAG、Chat、Session、OSS、MCP 路由：
   - 加入认证与权限；
   - 或从生产应用移除；
   - 不得保留可绕过新权限体系的入口。
8. 修复 Refresh Cookie 流程和 Logout Token 撤销。
9. JWT Secret 缺失时生产环境必须拒绝启动。

### 必须新增的测试

- owner/admin/member/editor/viewer 权限矩阵。
- 普通 member 无法读取未授权 KB。
- 用户 A 无法读取用户 B 的 document、chunk、session。
- viewer 无法上传、删除、重建索引。
- 已撤销 Refresh Token 无法继续刷新。
- 未认证用户无法访问受保护路由。

## Phase R3：修复文档上传、存储与 Worker

### 任务

1. 重新设计上传事务：
   - 流式计算大小与 SHA-256；
   - 可靠写入 COS；
   - 成功后写入有效 `storage_key`；
   - 失败时清理或标记为可恢复状态。
2. 使用线程池或异步适配封装同步 COS SDK，避免阻塞事件循环。
3. 修复 COS 环境变量命名。
4. Worker 增加：
   - 原子领取；
   - 锁续期；
   - 幂等处理；
   - 重试和死信；
   - 外部调用不长期持有数据库连接；
   - 可诊断错误码。
5. Embedding 失败时任务失败，不得写入零向量并标记 ready。
6. 修复 parent chunk ID 映射，保证父子关系引用真实数据库 ID。
7. 明确删除任务的数据和 COS 清理行为。

### 必须新增的测试

- 空文件、超限文件、不支持格式。
- COS 上传失败后的数据库状态。
- 重复文件上传。
- Worker 重试与达到最大次数后的 dead 状态。
- Worker 重复处理同一 revision 不产生重复 chunk。
- Embedding API 失败不会产生 ready 文档。
- 删除后无法再检索对应 chunk。

## Phase R4：实现可用的企业级混合检索

### 任务

1. 修复 pgvector 存储和查询。
2. 明确全文检索方案：
   - `pg_trgm`；
   - 或 `tsvector`；
   - 如组合使用，分别定义作用和评分。
3. 并行执行向量检索和文本检索。
4. 保留每种召回的原始分数和排名。
5. 正确实现 RRF；删除当前失效的二次加权逻辑，或重新设计可解释评分。
6. 所有检索必须在服务端应用已授权 KB 范围。
7. 增加超时、候选数量限制和查询日志。
8. 建立至少包含中文问题的检索评估集。

### 建议质量指标

最低要求：

- Recall@5
- MRR@10
- 无权限结果泄漏率必须为 0
- P95 检索延迟
- 空结果率

### 必须新增的测试

- 纯向量召回。
- 纯文本召回。
- 混合召回和 RRF 排序。
- 中文关键词召回。
- 文档过滤条件。
- 权限过滤。
- Embedding 服务异常。

## Phase R5：重构 Agent、Chat-RAG 与引用

### 任务

1. 将企业 RAG 工具真正接入现有 Chat Agent。
2. 工具从运行上下文获取用户身份和允许的 KB 范围。
3. Agent 根据问题自主决定是否检索，不强制每轮检索。
4. 禁止客户端覆盖服务端系统提示词；如需自定义，必须提供受控模板能力。
5. 复用项目统一 LLM 配置和客户端。
6. 统一 `chat_sessions`、`chat_messages`、`citations` 数据模型。
7. 引用必须绑定 assistant message，并保存 revision/chunk/文档信息及评分。
8. 会话读取执行所有权校验。
9. 流式错误仅返回稳定错误码和用户可理解信息，不泄漏内部异常。
10. 避免对每个 chunk 单独查询文档名，使用批量查询。

### 必须新增的测试

- 普通聊天问题不触发 RAG。
- 文档相关问题触发 RAG 工具。
- Agent 无法访问未授权 KB。
- 引用与最终回答消息正确绑定。
- 流式与非流式响应一致。
- 用户无法读取其他用户会话。
- 模型或客户端构造任意 chunk ID 无法越权。

## Phase R6：前端知识库管理闭环

### 任务

1. 前端必须调用修复后的真实 API，不使用静态假数据。
2. 支持 workspace/KB 切换和权限显示。
3. 支持上传、进度、失败原因、重试、重建索引、删除。
4. 支持检索测试和引用跳转。
5. 正确处理 401、403、409、413、429 和服务器错误。
6. Refresh Token 流程必须与后端一致。
7. 不在浏览器存储敏感 Refresh Token。

### 必须新增的测试

- 至少提供关键 API 的前后端集成验证。
- 上传到 ready 的完整流程。
- 权限不足时界面不展示危险操作，并正确处理后端 403。

## Phase R7：安全、审计、可观测性与发布

### 任务

1. 修复审计日志表和服务字段一致性。
2. 对登录、权限拒绝、文档操作、检索、聊天和管理操作记录审计事件。
3. CORS 使用明确允许域名，禁止通配 origin 与 credential 组合。
4. 限流使用可共享后端，或明确单实例限制并提供容量保护。
5. 使用结构化日志，包含 request ID、user ID、workspace ID 和错误码。
6. 增加健康检查：
   - liveness；
   - readiness；
   - 数据库；
   - 可选外部服务状态。
7. 新增部署前检查脚本和回滚说明。
8. 清理所有真实凭证和敏感默认值。

### 必须新增的测试

- CORS 配置测试。
- Rate limit 测试。
- 审计事件写入测试。
- 健康检查测试。
- 敏感信息扫描。

## Phase R8：最终验收与交付

### 必须执行的验证

```bash
cd /data/sage/backend

uv lock --check
uv run python -m compileall -q main.py api auth middleware rag agents db
uv run python -c "from fastapi import FastAPI; import main; assert isinstance(main.app, FastAPI)"
uv run pytest -q

cd /data/sage

git diff --check
git status --short
git grep -nEI 'Bearer [A-Za-z0-9._-]+|api[_-]?key[[:space:]]*=[[:space:]]*[^$]|password[[:space:]]*=[[:space:]]*[^$]'
```

同时必须在一次性数据库执行：

```bash
alembic upgrade head
alembic current
alembic downgrade base
alembic upgrade head
```

并完成以下端到端流程：

1. 创建用户和 workspace。
2. 创建知识库并授权不同角色。
3. 上传测试文档。
4. Worker 将文档处理至 ready。
5. 执行向量、全文和混合检索。
6. Agent 自主调用知识库工具并生成引用。
7. 验证无权限用户无法读取 KB、文档、chunk 和会话。
8. 删除文档并确认无法继续检索。
9. 检查审计日志完整记录上述操作。

## 6. 测试目录建议

建议建立：

```text
backend/tests/
├── conftest.py
├── unit/
│   ├── test_permissions.py
│   ├── test_embedding_service.py
│   ├── test_hybrid_retrieval.py
│   └── test_config.py
├── integration/
│   ├── test_migrations.py
│   ├── test_auth_flow.py
│   ├── test_document_lifecycle.py
│   ├── test_worker.py
│   ├── test_search_api.py
│   └── test_chat_rag.py
└── security/
    ├── test_tenant_isolation.py
    └── test_route_authentication.py
```

测试不得依赖生产数据库、真实生产 COS Bucket 或真实用户数据。

## 7. Git 提交要求

建议按以下粒度提交：

```text
fix(rag): establish test and configuration baseline
fix(rag): unify database schema and migrations
fix(auth): enforce workspace and knowledge base isolation
fix(rag): make document ingestion reliable and idempotent
fix(rag): implement functional hybrid retrieval
fix(agent): integrate permission-aware RAG tools and citations
fix(ui): complete knowledge base management workflow
fix(security): harden audit monitoring and release checks
test(rag): add end-to-end enterprise RAG acceptance coverage
```

每个提交必须满足：

- 不包含真实凭证。
- `git diff --check` 通过。
- 相关测试通过。
- 提交说明准确描述实际完成内容。

## 8. 最终交付物

GLM 5.1 最终必须交付：

1. 修复后的代码和迁移。
2. 更新后的 `uv.lock`。
3. 完整自动化测试。
4. 一次性数据库迁移验证结果。
5. 端到端测试结果。
6. API 和环境变量文档。
7. 部署、回滚和数据迁移说明。
8. 安全检查结果。
9. 检索质量评估结果。
10. 最终 Git 提交列表。

## 9. 完成定义

仅当以下条件全部满足时，才可声明返工完成：

- FastAPI 应用可以正常导入和启动。
- 空数据库可完整升级、降级并再次升级。
- ORM、迁移和运行时 SQL 完全一致。
- 文档能够从上传处理到 ready，并可被检索。
- Embedding 失败不会产生伪成功数据。
- 向量、全文和混合检索均有真实测试证明可用。
- Agent 已使用新版、权限感知的企业 RAG 工具。
- Chat-RAG 引用可追溯到受权限保护的文档片段。
- 租户隔离测试全部通过，跨用户和跨 workspace 泄漏率为 0。
- 所有核心 API 有自动化测试。
- `uv lock --check`、`pytest`、`git diff --check` 全部通过。
- 仓库中没有真实凭证。
- 工作区干净。
- 验收报告包含实际命令和结果，不使用未经证明的“全部成功”描述。

## 10. 最终报告模板

GLM 5.1 完成后必须使用以下结构回复：

```markdown
# Sage 企业 RAG 返工完成报告

## 完成范围
- ...

## 数据库迁移验证
- 空库升级：
- 降级：
- 再次升级：
- 最终 revision：

## 自动化测试
- 测试总数：
- 通过：
- 失败：
- 跳过：

## 端到端验证
- 文档上传与处理：
- 混合检索：
- Agent 自主检索：
- 引用：
- 权限隔离：
- 删除：

## 安全检查
- 凭证扫描：
- CORS：
- Refresh Token：
- 审计日志：

## Git 提交
- `<sha> <message>`

## 剩余风险
- ...

## 未完成事项
- 必须明确列出，不得省略。
```
