# Sage 企业 RAG 全栈返工与可见交付计划 V2

> 执行对象：GLM 5.1  
> 项目目录：`/data/sage`  
> 线上访问地址：`https://lizhiqi.site/sage/`  
> 执行基线：`29805ea fix(frontend): 修复头像显示JS语法错误`  
> 缺陷参考：`docs/RAG_ENTERPRISE_REWORK_DELIVERY.md`  
> 本计划优先级：高于此前阶段完成声明；此前未通过验收的内容一律视为未完成。

## 1. 本轮交付目标

本轮不是继续新增孤立 API、独立 HTML 或后端文件，而是完成一个用户可以从 Sage 主页面实际进入、登录、操作和验证的企业知识库闭环。

最终用户必须能够在 `https://lizhiqi.site/sage/` 中完成：

1. 登录并保持会话。
2. 查看和切换工作空间。
3. 查看、创建和管理有权限的知识库。
4. 上传文档并看到真实处理进度。
5. 查看失败原因，重试、重建索引或删除文档。
6. 在主聊天界面选择知识库或允许 Agent 自主检索。
7. 查看回答中的真实引用并跳转到来源信息。
8. 刷新浏览器后仍保持正确状态。
9. 无权限用户无法看到或访问未授权资源。

只有浏览器端真实流程通过，才允许声明完成。

## 2. 当前真实状态

### 2.1 Git 与部署状态

| 项目 | 当前状态 |
|---|---|
| Sage 本地分支 | `master`，比 `origin/master` 超前 9 个提交 |
| 最新提交 | `29805ea` |
| GLM 返工提交 | `4545b26 fix(rag): Sage 企业 RAG 返工修复` |
| Sage 后端服务 | 已补充本地 JWT Secret 并重启，当前 active |
| 后端新路由 | 重启后已加载 |
| 当前数据库 revision | `2fd9fffa9f16` |
| Alembic head | `stage7_audit_security` |
| 主前端 | 基本仍是企业 RAG 交付前状态 |
| 企业知识库页面 | 孤立 HTML 预览，不是完整产品流程 |

### 2.2 当前未提交修改

以下修改用于让用户看见 GLM 实际交付的孤立页面，执行时必须保留并合理整合，不得直接覆盖：

- `/data/sage/frontend/index.html`
  - 左上角菜单新增“企业知识库预览”入口。
- `/data/sage/backend/static/admin/knowledge-base.html`
  - 增加预览说明。
  - 未登录时允许查看页面布局。
  - API Base 改为 `/sage/api/v1`。
- `/data/sage/docs/RAG_ENTERPRISE_REWORK_DELIVERY.md`
  - 第一版完整缺陷和返工要求。
- `/data/sage/docs/RAG_FULLSTACK_DELIVERY_PLAN_V2.md`
  - 本计划。
- `/data/personal-blog/nginx/nginx.conf`
  - 已增加 `/sage/admin/` 到 Sage 后端的代理，用于预览。

不得使用 `git reset --hard`、`git checkout --` 或覆盖文件的方式丢弃上述修改。

### 2.3 当前可见入口

- Sage 主页面：`https://lizhiqi.site/sage/`
- 企业知识库预览：`https://lizhiqi.site/sage/admin/knowledge-base.html`
- Sage API 本机：`http://127.0.0.1:8888`

预览页当前只用于看布局，不能视为交付完成。

### 2.4 已确认的全栈断点

1. GLM 的 `4545b26` 几乎全部是后端修改，主前端没有企业知识库集成。
2. `backend/static/admin/knowledge-base.html` 是孤立页面，没有接入 Sage 主应用状态和组件体系。
3. 项目没有完整登录页面或登录弹窗，预览页却依赖 `localStorage.access_token`。
4. Refresh Token、Cookie、主前端请求封装尚未形成闭环。
5. 主前端 `frontend/js/sage-knowledge.js` 仍调用旧版 `/sage/api/v1/rag/collections` API。
6. 企业知识库使用 workspace/knowledge-base/document 新 API，两套前端和两套 API 并存。
7. 预览页知识库路径与后端真实路径不一致：
   - 页面调用：`/workspaces/{id}/knowledge-bases`
   - 当前后端实际路径：`/knowledge-bases/workspaces/{id}/knowledge-bases`
8. 当前数据库只在首个 migration revision，尚未升级到 head。
9. 独立管理页没有通过 Nginx 和浏览器端真实流程验收。
10. 后端 OpenAPI 存在重复 operation ID 警告，说明路由被重复挂载。
11. Worker 是否部署、运行和消费任务尚未证明。
12. 企业知识库操作、检索、Chat-RAG 和引用均没有浏览器端验收证据。

## 3. 强制交付原则

### 3.1 禁止事项

GLM 5.1 不得：

1. 新增另一个孤立 HTML 页面作为完成证明。
2. 只展示文件数量、代码行数或 API 列表。
3. 只执行 `compileall` 后声称功能完成。
4. 只修后端而不修改主前端。
5. 使用静态假数据代替真实 API。
6. 使用捕获异常后返回成功的方式掩盖错误。
7. 跳过数据库 migration、Worker 和浏览器测试。
8. 未重启服务就声称部署完成。
9. 在未验证线上 URL 前声称用户可访问。
10. 覆盖当前未提交修改或其他项目的无关修改。
11. 把真实 Secret、Token、数据库密码提交到 Git。
12. 在验收失败时使用“基本完成”“核心完成”“阶段完成”等模糊描述。

### 3.2 主前端唯一入口

企业知识库必须集成到现有主前端：

```text
/data/sage/frontend/index.html
/data/sage/frontend/js/
/data/sage/frontend/css/sage.css
```

正式入口必须位于：

```text
https://lizhiqi.site/sage/
```

`backend/static/admin/knowledge-base.html` 可以保留为开发调试页，但不得作为正式交付入口。

### 3.3 API 唯一约定

必须选择并统一一套正式 API 路径。

建议：

```text
/api/v1/auth/*
/api/v1/workspaces/*
/api/v1/workspaces/{workspace_id}/knowledge-bases/*
/api/v1/knowledge-bases/{knowledge_base_id}/documents/*
/api/v1/rag/search
/api/v1/chat-rag/*
```

要求：

- 后端路由、OpenAPI、前端调用和测试必须一致。
- 删除重复路由挂载和重复 operation ID。
- 明确旧版 `/rag/collections` API 的处置：
  - 完成兼容迁移；
  - 或从主前端和生产路由移除。
- 不得让主前端继续混用旧版 collection 模型和新版 workspace/KB 模型。

## 4. 实施阶段

## Phase V0：建立可重复的真实验收基线

### 任务

1. 检查并保留当前未提交修改。
2. 记录当前线上页面截图或 DOM 关键结构。
3. 建立浏览器端 E2E 测试工具，建议使用 Playwright。
4. 建立独立测试数据库，不使用生产数据完成开发测试。
5. 建立后端、Worker、Nginx 的部署检查脚本。
6. 将测试和开发所需依赖加入 `pyproject.toml` 并更新 `uv.lock`。
7. 新增统一验证脚本，例如：

```text
scripts/verify_fullstack_delivery.sh
```

### 验收

- 能自动打开 `/sage/` 并确认页面加载。
- 能检测 Sage API 是否在线。
- 能检测数据库 current revision。
- 能检测 Worker 是否运行。
- `uv lock --check` 通过。
- `git diff --check` 通过。

### 建议提交

```text
test(fullstack): establish browser and deployment acceptance baseline
```

## Phase V1：完成数据库迁移与后端可运行基线

### 任务

1. 解决 `docs/RAG_ENTERPRISE_REWORK_DELIVERY.md` 中所有数据库模型和 migration 冲突。
2. 在一次性空数据库执行：
   - `upgrade head`
   - `downgrade base`
   - 再次 `upgrade head`
3. 为当前 Sage 开发数据库制定升级方案。
4. 备份后将当前数据库从 `2fd9fffa9f16` 升级至 `stage7_audit_security`。
5. 验证真实表、列、索引、扩展与运行时 SQL 一致。
6. 修复重复路由挂载和 OpenAPI duplicate operation ID。
7. 确保后端重启后保持 active。

### 验收

```bash
cd /data/sage/backend
uv run alembic current
uv run alembic heads
uv run pytest -q
sudo systemctl restart sage-backend.service
systemctl is-active sage-backend.service
curl -fsS http://127.0.0.1:8888/
curl -fsS http://127.0.0.1:8888/openapi.json
```

要求：

- 当前数据库 revision 等于 head。
- OpenAPI 无重复 operation ID 警告。
- 后端重启后无 traceback。

### 建议提交

```text
fix(backend): unify enterprise RAG schema routes and migrations
```

## Phase V2：统一认证与主前端会话

### 任务

1. 在 Sage 主前端实现登录体验：
   - 登录页、弹窗或主页面登录状态；
   - 登录失败提示；
   - 登出；
   - 当前用户显示。
2. 建立统一前端 API Client：
   - 自动附带 Access Token；
   - Refresh Token 使用 HttpOnly Cookie；
   - 401 自动刷新一次；
   - 刷新失败进入未登录状态；
   - 403、409、413、429 和 5xx 有明确提示。
3. 不允许各模块分别手写 Token 读取和刷新逻辑。
4. 不允许将 Refresh Token 写入 localStorage。
5. 主前端显示当前 workspace 和角色。
6. 验证 `/sage/api/` Nginx 代理与 Cookie Path/SameSite/Secure 配置。

### 必须新增的测试

- 用户注册或管理员创建用户流程。
- 登录成功、登录失败、刷新、登出。
- 浏览器刷新后用户状态正确恢复。
- Access Token 过期后自动刷新。
- Refresh Token 失效后回到登录状态。

### 浏览器验收

用户从 `https://lizhiqi.site/sage/` 完成登录，不手工打开 DevTools 写 Token。

### 建议提交

```text
feat(frontend): integrate authentication and session lifecycle
```

## Phase V3：将企业知识库真正集成到 Sage 主前端

### 任务

1. 重构 `frontend/js/sage-knowledge.js`：
   - 停止使用旧版 `/rag/collections` 作为主模型；
   - 改用 workspace、knowledge base、documents 新 API；
   - 使用统一 API Client。
2. 在现有“知识库”工具面板内完成：
   - workspace 选择；
   - workspace 角色展示；
   - KB 列表；
   - KB 创建；
   - KB 详情；
   - KB 权限展示；
   - 文档列表；
   - 文档状态。
3. 保持现有 Sage 视觉语言，不把独立管理页 iframe 或原样嵌入主页面。
4. 根据权限隐藏或禁用创建、上传、删除、重建等操作。
5. 为加载、空状态、错误、无权限状态提供明确 UI。
6. 将“企业知识库预览”入口在正式集成完成后删除或改为开发调试入口。

### 必须新增的测试

- 主前端知识库按钮可打开企业知识库面板。
- workspace 和 KB 数据来自真实 API。
- owner/editor/viewer 展示不同操作。
- 页面刷新后仍保持合理选择状态。
- 无数据和 API 错误时界面不会崩溃。

### 浏览器验收

从 `/sage/` 点击“知识库”即可查看企业知识库，不跳转到孤立 HTML。

### 建议提交

```text
feat(frontend): integrate enterprise knowledge base into Sage workspace
```

## Phase V4：完成文档上传到可检索的全链路

### 任务

1. 在主前端实现真实上传：
   - 文件选择和拖拽；
   - 格式和大小校验；
   - 上传进度；
   - 失败原因；
   - 重试。
2. 部署并管理 RAG Worker：
   - 增加 systemd service；
   - 自动启动；
   - 可查询状态；
   - 日志可诊断。
3. 主前端轮询或订阅文档处理状态。
4. 支持重建索引和删除。
5. Embedding 或解析失败必须在 UI 中显示真实失败状态。
6. 文档 ready 后能够通过检索 API 找到。

### 必须新增的测试

- 上传 TXT/MD 测试文档。
- 文档从 queued 进入 ready。
- Worker 停止时文档不会伪装 ready。
- Embedding 失败显示 failed。
- 重试后可恢复。
- 删除后无法再检索。

### 浏览器验收

用户在 `/sage/` 上传测试文档，看到进度变为 ready，并能检索到文档内容。

### 建议提交

```text
feat(rag): deliver observable document ingestion workflow
```

## Phase V5：完成检索、Agent 和引用的主聊天集成

### 任务

1. 在主聊天界面提供合理的知识库使用方式：
   - 可选择当前知识库范围；
   - 或开启“允许 Agent 使用知识库”；
   - 不要求用户手填 KB ID。
2. 将权限感知的企业 RAG 工具接入真实 Chat Agent。
3. Agent 根据问题决定是否检索。
4. 普通聊天问题不应无条件检索。
5. 回答中展示结构化引用卡片：
   - 文件名；
   - 页码或章节；
   - 摘要；
   - 相关度；
   - 可展开来源。
6. 流式回答完成后引用应稳定展示。
7. 会话历史恢复后引用仍存在。
8. 所有检索和引用都执行租户权限校验。

### 必须新增的测试

- 普通聊天不触发 RAG。
- 文档问题触发 RAG。
- 回答包含真实引用。
- 用户无法通过聊天读取未授权知识库。
- 刷新页面后历史消息引用仍显示。
- 流式和非流式结果都可用。

### 浏览器验收

在 `/sage/` 主聊天提问上传文档中的内容，回答展示可追溯引用。

### 建议提交

```text
feat(agent): connect enterprise RAG and citations to main chat
```

## Phase V6：完成管理功能与权限可视化

### 任务

1. 在主前端实现 workspace 管理：
   - 创建；
   - 成员列表；
   - 角色管理。
2. 实现 KB 成员和角色管理。
3. 普通 member 只能看到显式授权 KB。
4. viewer 只能查看和检索。
5. editor 可管理文档但不可管理 workspace。
6. owner/admin 可执行对应管理操作。
7. 所有前端限制必须由后端权限再次保证。

### 必须新增的测试

- 完整角色矩阵测试。
- 跨用户、跨 workspace、跨 KB 越权测试。
- 前端不可见操作通过直接 API 调用也必须被拒绝。

### 建议提交

```text
feat(auth): complete workspace and knowledge base permission UX
```

## Phase V7：部署、Nginx 与线上可见交付

### 任务

1. 将 Sage 所需 Nginx 配置纳入明确部署文档。
2. 确保以下路径线上可访问：
   - `/sage/`
   - `/sage/api/v1/...`
3. 正式功能完成后决定是否保留：
   - `/sage/admin/knowledge-base.html`
4. 配置并验证：
   - Sage backend systemd；
   - RAG Worker systemd；
   - 环境变量；
   - 数据库 migration；
   - Nginx reload；
   - 回滚流程。
5. 每次部署后必须重启对应服务并验证加载的是新代码。
6. 增加部署版本信息接口或页面标记，避免无法判断运行版本。

### 线上验收命令

```bash
systemctl is-active sage-backend.service
systemctl is-active sage-rag-worker.service
curl -fsS https://lizhiqi.site/sage/
curl -fsS https://lizhiqi.site/sage/api/v1/auth/me
```

`auth/me` 未登录时允许返回 401，但必须证明请求进入 Sage 后端。

### 建议提交

```text
chore(deploy): make Sage enterprise RAG deployment reproducible
```

## Phase V8：浏览器端最终验收

### 强制 E2E 场景

必须使用真实浏览器自动化或人工浏览器逐项验证，并提供结果：

#### 场景 A：Owner 完整流程

1. 打开 `/sage/`。
2. 登录。
3. 创建 workspace。
4. 创建知识库。
5. 上传测试文档。
6. 等待文档 ready。
7. 在知识库面板执行检索。
8. 在主聊天提问文档内容。
9. 查看引用。
10. 删除文档并确认无法再检索。

#### 场景 B：Viewer 权限

1. Owner 将 Viewer 加入指定 KB。
2. Viewer 登录。
3. Viewer 可查看和检索该 KB。
4. Viewer 不可上传、删除、重建索引或管理成员。
5. Viewer 无法访问未授权 KB。

#### 场景 C：会话与引用恢复

1. 完成带引用的 Chat-RAG 对话。
2. 刷新浏览器。
3. 恢复会话。
4. 回答和引用仍正确显示。

#### 场景 D：失败可见性

1. 模拟 Worker 或 Embedding 失败。
2. 前端显示 failed 和可理解原因。
3. 恢复服务后执行重试。
4. 文档最终进入 ready。

### 最终验收门槛

以下所有条件必须同时满足：

- `/sage/` 主界面存在真实可见变化。
- 用户不需要手工写 Token 或访问隐藏 URL。
- 企业知识库不依赖孤立管理 HTML。
- 当前数据库 revision 等于 Alembic head。
- 后端与 Worker 均处于 active。
- 文档上传到检索全链路通过。
- 主聊天 Agent 和引用全链路通过。
- 权限隔离测试通过。
- 浏览器 E2E 全部通过。
- 后端自动化测试通过。
- `uv lock --check` 和 `git diff --check` 通过。
- 线上 URL 已验证。
- 最终工作区干净。

### 建议提交

```text
test(e2e): prove visible enterprise RAG delivery in Sage
```

## 5. 必须修改或明确处置的文件

GLM 5.1 至少需要审查并按实际需要修改以下内容：

### 主前端

```text
frontend/index.html
frontend/css/sage.css
frontend/js/sage-core.js
frontend/js/sage-ui.js
frontend/js/sage-tools.js
frontend/js/sage-knowledge.js
```

建议新增：

```text
frontend/js/sage-api.js
frontend/js/sage-auth.js
frontend/js/sage-workspaces.js
frontend/js/sage-citations.js
```

### 后端与部署

```text
backend/main.py
backend/api/v1/__init__.py
backend/api/v1/auth.py
backend/api/v1/workspaces.py
backend/api/v1/knowledge_bases.py
backend/api/v1/documents.py
backend/api/v1/search.py
backend/api/v1/chat_rag.py
backend/rag/workers/ingestion_worker.py
backend/rag/services/*
backend/alembic/versions/*
backend/.env.example
backend/pyproject.toml
backend/uv.lock
systemd/*
```

外部部署配置：

```text
/data/personal-blog/nginx/nginx.conf
```

修改外部配置时必须只修改 Sage 相关块，不得覆盖其他站点现有修改。

## 6. 验证命令清单

### 静态与单元测试

```bash
cd /data/sage/backend
uv lock --check
uv run python -m compileall -q main.py api auth middleware rag agents db
uv run pytest -q
```

### 数据库

```bash
uv run alembic current
uv run alembic heads
```

必须另行提供一次性数据库完整升级、降级和再次升级结果。

### 服务

```bash
sudo systemctl restart sage-backend.service
sudo systemctl restart sage-rag-worker.service
systemctl is-active sage-backend.service
systemctl is-active sage-rag-worker.service
```

### Nginx 与线上

```bash
docker exec blog-nginx nginx -t
docker exec blog-nginx nginx -s reload
curl -fsS https://lizhiqi.site/sage/
curl -sS -o /dev/null -w '%{http_code}\n' https://lizhiqi.site/sage/api/v1/auth/me
```

### Git

```bash
cd /data/sage
git diff --check
git status --short
git log --oneline -20
```

## 7. 最终交付报告格式

GLM 5.1 必须按以下格式回复：

```markdown
# Sage 企业 RAG 全栈可见交付报告

## 主前端可见变化
- 修改位置：
- 用户入口：
- 浏览器验证 URL：
- 截图或 E2E 证据：

## 登录与会话
- 登录：
- 自动刷新：
- 登出：
- 浏览器刷新恢复：

## 知识库管理闭环
- Workspace：
- KB：
- 文档上传：
- Worker：
- 状态与失败处理：

## Chat-RAG 与引用
- Agent 自主检索：
- 引用：
- 历史恢复：

## 数据库迁移
- 迁移前 revision：
- 迁移后 revision：
- 空库升级：
- 降级与再次升级：

## 权限验收
- Owner：
- Editor：
- Viewer：
- 跨租户隔离：

## 自动化测试
- 后端测试数量与结果：
- 浏览器 E2E 数量与结果：

## 部署验证
- Backend 状态：
- Worker 状态：
- Nginx：
- 线上 URL：
- 运行版本：

## Git 提交
- `<sha> <message>`

## 未完成事项和剩余风险
- 必须如实列出。
```

## 8. 完成定义

当用户打开 `https://lizhiqi.site/sage/` 时，能够直接看到并使用企业知识库和 Chat-RAG 能力，才算完成。

“新增了 API”“新增了独立 HTML”“代码可以编译”“文件已经提交”均不构成完成。
