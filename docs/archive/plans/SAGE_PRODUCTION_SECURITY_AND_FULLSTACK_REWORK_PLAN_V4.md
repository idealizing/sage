# Sage 生产安全与全栈闭环返工计划 V4

> 执行对象：GLM 5.1  
> 项目目录：`/data/sage`  
> 线上入口：`https://lizhiqi.site/sage/`  
> 制定日期：2026-06-09  
> 本计划依据真实 Chromium + Playwright 审计结果制定

## 0. 给 GLM 5.1 的执行指令

本轮不是继续增加功能数量，而是把现有 Sage 从“新旧功能叠加的演示版本”返工为可以安全使用、可以真实验收的企业 RAG 系统。

必须直接修改代码、部署服务并运行验证。不得只输出分析、完成报告或接口清单。

执行优先级固定如下：

```text
P0 数据泄露与越权风险
P0 登录/注册 UI 阻断
P0 RAG Worker 缺失
P1 新旧 API 统一和租户隔离
P1 文档上传、处理、检索、引用完整闭环
P2 视觉、可访问性和工程质量
```

出现以下任一情况时，不得声明完成：

- 真实浏览器单击一次登录按钮产生多个模态框；
- 未登录用户可以读取会话、消息、知识库、记忆或 MCP 信息；
- 登录用户可以访问其他用户或其他工作空间的数据；
- `sage-rag-worker.service` 不存在或未运行；
- 文档上传后无法进入 `ready`，或 Chat-RAG 无法引用该文档；
- 只验证了 API、静态文件或 JavaScript 语法，没有运行真实浏览器 E2E；
- 自动化测试失败、被跳过，或测试只验证“元素存在”而未验证完整交互；
- 工作区中的既有修改被回退或覆盖。

## 1. 当前已确认的真实状态

### 1.1 登录阻断

真实浏览器测试已确认：

- 登录按钮本身可见、可点击且没有被遮挡；
- 单击一次 `#sage-login-btn` 会创建两个 `.sage-modal-overlay`；
- 注册成功后只关闭一个模态框，另一个模态框继续拦截页面点击；
- 用户表面上看到登录窗口或成功提示，但后续操作无法进行。

重复绑定位置：

```text
frontend/js/sage.js:19
frontend/js/sage-auth.js:238
frontend/js/sage-auth.js:267
```

### 1.2 未认证数据暴露

真实浏览器和未携带 Token 的请求已确认以下接口返回 `200`：

```text
GET /sage/api/v1/sessions
GET /sage/api/v1/sessions/{thread_id}/messages
GET /sage/api/v1/rag/collections
GET /sage/api/v1/memory-viz/stats
GET /sage/api/v1/admin/mcp-servers
```

未登录用户打开首页即可看到历史会话及聊天消息。

当前旧接口缺少统一认证和租户隔离：

```text
backend/api/v1/sessions.py
backend/api/v1/chat.py
backend/rag/api/*
backend/api/v1/memory_viz.py
backend/api/v1/mcp_servers.py
```

不能只给这些接口增加 `Depends(get_current_user)` 后就宣布完成。部分旧表和接口没有 `user_id`、`workspace_id` 归属，加登录判断后仍会造成登录用户之间的数据越权。

### 1.3 新旧 RAG API 并存

当前同时存在：

- 新企业 API：工作空间、企业知识库、文档、混合检索、Chat-RAG；
- 旧全局 API：`/rag/collections`、旧文档接口和旧会话接口。

新企业 API 多数已使用 `get_current_user` 和 `permission_service`，旧 API 仍按全局数据运行。必须明确退役旧接口或将其迁移到新权限模型，不能继续并行暴露。

### 1.4 Worker 与运行状态

当前服务状态：

```text
sage-backend.service: active
sage-rag-worker.service: inactive / unit not found
```

仓库中存在：

```text
backend/rag/workers/ingestion_worker.py
backend/scripts/start_worker.sh
```

但缺少可用的 `systemd/sage-rag-worker.service` 和线上运行验收。

### 1.5 前端和测试质量

- 当前唯一 Playwright 测试只验证“至少有一个模态框可见”，所以两个模态框出现时仍通过；
- `frontend/package.json` 的 `npm test` 仍是默认失败脚本；
- 注册流程仍使用原生 `prompt()`；
- `sage-auth.js` 存在 `window.window.SageAPI` 和乱码注释；
- 页面依赖外部 Highlight.js CDN，线上出现 ORB 阻止；
- 历史 COS 签名图片失效后显示破图；
- 生产菜单仍包含“企业知识库预览”调试入口。

### 1.6 当前工作区保护

当前分支相对远端领先多个提交，且存在大量未提交修改和未跟踪文件。

执行前必须保存以下输出：

```bash
cd /data/sage
git status --short --branch
git diff --stat
git log --oneline --decorate -15
```

禁止：

```text
git reset --hard
git checkout -- <file>
git clean -fd
删除或覆盖当前未提交文件
回退其他 Agent 或用户已有修改
未经明确授权推送远端
```

## 2. 本轮必须采用的架构决策

### 2.1 默认私有原则

除明确公开接口外，所有 `/api/v1` 业务接口默认要求认证。

允许公开：

```text
GET  /                      健康检查，不返回敏感配置
GET  /health                基础存活检查
POST /api/v1/auth/register  若产品允许公开注册
POST /api/v1/auth/login
POST /api/v1/auth/refresh
静态前端资源
```

必须认证并进行资源级授权：

```text
会话和消息
普通聊天和 Chat-RAG
工作空间及成员
知识库及成员
文档、上传、下载和重建索引
搜索、统计、引用
记忆可视化
MCP 管理
审计日志
```

认证只证明“是谁”，资源级授权必须继续证明“能否访问这个 workspace、KB、document、session 或 MCP 管理功能”。

### 2.2 旧接口处理原则

对每一个旧接口只能选择以下一种处理方式：

1. 删除路由挂载并让前端完全迁移到新企业 API；
2. 提供兼容适配层，但底层必须使用新数据模型和 `permission_service`；
3. 暂时返回 `410 Gone`，并记录迁移说明。

禁止保留无租户归属的全局读写接口。

建议：

- 退役 `backend/rag/api/*` 暴露的旧 `/rag/collections` 全局接口；
- 主前端统一使用 `knowledge_bases.py`、`documents.py`、`search.py` 和 `chat_rag.py`；
- 旧前端若仍依赖旧 API，应同步迁移，不得为了兼容继续公开旧接口。

### 2.3 会话归属原则

现有 LangGraph checkpoint 的 `thread_id` 本身不能证明所有权。

必须建立可查询的会话归属记录，至少包含：

```text
session_id/thread_id
user_id
workspace_id
created_at
updated_at
title
session_type
```

所有新会话必须先创建归属记录，再允许聊天、读取、删除或恢复。

历史 checkpoint 不得自动归属给“第一个登录的人”或“当前访问者”。历史记录应：

- 迁移到明确指定的管理员/用户；
- 或标记为 legacy/quarantined，仅允许迁移管理员处理；
- 或在确认不需要后安全归档。

### 2.4 单一前端 API 客户端

所有需要认证的前端请求必须经过统一的 `SageAPI` 客户端：

- 自动附带 Access Token；
- 401 时最多刷新一次；
- 刷新失败后清理状态并进入未登录界面；
- 禁止多个模块各自实现 Token、401 和刷新逻辑；
- 禁止无限刷新循环；
- 禁止业务模块直接使用裸 `axios` 绕过认证客户端。

### 2.5 单一模态框和单一事件所有者

每个关键按钮只能有一个模块负责绑定。

登录按钮由认证模块负责，主入口只调用认证模块初始化，不再次绑定登录事件。

`showLoginModal()` 必须幂等：

- 已存在登录模态框时聚焦已有模态框；
- 不创建第二个 overlay；
- 关闭操作必须清理事件、DOM 和状态；
- 注册、登录成功后不得留下隐藏或透明 overlay。

## 3. Phase 0：建立安全基线和可复现证据

### 3.1 保存当前状态

创建本轮报告目录：

```text
artifacts/rework-v4/
├── baseline/
├── backend-tests/
├── frontend-tests/
├── screenshots/
└── final/
```

保存：

- Git 状态；
- 当前数据库 revision；
- 当前 systemd 服务状态；
- 当前 OpenAPI 路由；
- 未登录接口状态矩阵；
- 桌面、平板、手机截图；
- 浏览器 console、pageerror、requestfailed。

敏感 Token、Cookie、Authorization、MCP header 和真实密码不得写入 artifacts。

### 3.2 建立失败测试

在修改前先添加能够稳定复现当前缺陷的测试：

```text
frontend/tests/e2e/login-modal.spec.js
backend/tests/security/test_public_api_boundary.py
backend/tests/security/test_session_isolation.py
backend/tests/security/test_legacy_rag_boundary.py
backend/tests/security/test_mcp_admin_boundary.py
```

基线测试应明确失败，并证明：

- 单击一次登录按钮后 overlay 数量错误；
- 未登录请求可以读取敏感数据；
- 用户 A 可以尝试读取用户 B 的资源；
- 旧 RAG 接口仍公开；
- MCP 列表仍公开。

### 3.3 Phase 0 验收

- 保存真实失败证据；
- 测试失败原因与已知问题一致；
- 没有修改或删除用户现有数据；
- 没有泄露凭证。

## 4. Phase 1：修复登录、注册和前端启动流程

### 4.1 消除重复登录绑定

必须完成：

- 删除 `sage.js` 与 `sage-auth.js` 中的一处重复绑定；
- 登录按钮绑定逻辑只保留一个所有者；
- `SageAuth.init()` 可重复调用但不会重复绑定；
- `showLoginModal()` 增加实例锁或现存 DOM 检查；
- 登录、注册成功后确认 `.sage-modal-overlay` 数量为 `0`；
- 关闭后再次打开仍只能产生一个 overlay。

### 4.2 重构登录/注册模态框

要求：

- 增加明确关闭按钮；
- 点击遮罩和按 Escape 可关闭；
- 默认聚焦用户名；
- Enter 可提交；
- 登录和注册拥有独立、明确表单状态；
- 将显示名称作为注册表单字段，删除原生 `prompt()`；
- 提交期间按钮 loading 且防重复提交；
- API 错误在表单内展示；
- 输入框添加正确的 `autocomplete`；
- 清理所有事件监听和临时 DOM；
- 使用语义化 dialog、label 和可访问焦点管理。

### 4.3 清理认证模块

必须修复：

- `window.window.SageAPI` 改为明确的 `window.SageAPI`；
- 清理乱码注释；
- 明确 Access Token、Refresh Cookie 和用户状态生命周期；
- 页面刷新时先恢复认证状态，再加载私有数据；
- 初始化失败时显示可理解的状态，不得静默加载全局历史数据。

### 4.4 登录前页面行为

未登录时：

- 不调用私有会话、消息、工作空间、知识库、记忆或 MCP API；
- 不显示任何历史私人内容；
- 展示明确的未登录欢迎页和登录/注册入口；
- RAG 控制栏、知识库选择器和私有工具不得以半可用状态误导用户。

### 4.5 Phase 1 E2E

必须断言：

```text
单击一次登录按钮 -> overlay count === 1
重复调用初始化 -> overlay count 仍为 1
输入框可编辑
注册成功 -> overlay count === 0
登录成功 -> overlay count === 0
登录后知识库按钮可点击
关闭后页面无透明元素拦截点击
桌面和手机均通过
```

## 5. Phase 2：统一后端认证边界并退役危险旧接口

### 5.1 建立 API 安全清单

列出 OpenAPI 中每个业务路由，逐项标记：

```text
路由
是否公开
认证依赖
资源级权限依赖
数据所属 workspace/user
对应测试
处理方式：保留/迁移/退役
```

清单必须覆盖 `main.py` 中挂载的所有 router。

### 5.2 会话与普通聊天

修复：

```text
backend/api/v1/sessions.py
backend/api/v1/chat.py
frontend/js/sage-core.js
```

要求：

- 会话列表只返回当前用户有权访问的会话；
- 获取消息前验证 session ownership；
- 删除会话前验证 ownership；
- 普通聊天发送前验证 session ownership；
- 新建会话时记录 `user_id` 和 `workspace_id`；
- 不允许客户端只凭任意 `thread_id` 读取、写入或删除；
- 使用不可预测 ID，但仍必须检查授权；
- 用户 A 请求用户 B 会话统一返回 `404` 或产品定义的 `403`，不得泄露存在性。

### 5.3 旧 RAG API

处理：

```text
backend/rag/api/*
backend/main.py 中 rag_router 挂载
```

要求：

- 确认主前端和其他调用方是否仍使用旧路由；
- 完成调用迁移后移除旧全局路由挂载；
- 如果暂时不能移除，返回 `410 Gone`，不得继续读写全局数据；
- 不得简单给旧全局数据库操作添加认证后继续使用；
- OpenAPI 不再出现危险的全局知识库增删改查。

### 5.4 记忆可视化

修复：

```text
backend/api/v1/memory_viz.py
frontend/js/sage-ui.js
```

要求：

- 所有记忆读取、图谱、删除接口要求认证；
- 查询必须按当前用户或被授权 workspace 过滤；
- 删除前执行资源级授权；
- 未登录不加载记忆数据；
- 用户 A 不得读取或删除用户 B 记忆。

### 5.5 MCP 管理

修复：

```text
backend/api/v1/mcp_servers.py
backend/api/v1/mcp_security.py
frontend/js/sage-mcp.js
```

要求：

- `optional_admin_password` 不得保护生产管理接口；
- MCP 列表和详情不再公开；
- 增加明确的平台管理员授权机制；
- 普通登录用户不能管理 MCP；
- 响应不得返回 env、Authorization header、Secret、Bearer、完整敏感 URL 参数；
- 日志接口必须脱敏；
- 管理操作写入审计日志；
- 所有启动、停止、重启、测试、创建、删除均要求管理员权限。

### 5.6 其他路由

逐项审查：

```text
documents_router
oss_router
search_router
chat_rag_router
statistics_router
审计接口
下载或签名 URL 接口
```

要求每一个资源 ID 在使用前都经过权限检查。特别检查“把 document_id 误传给知识库权限函数”等参数错位问题。

### 5.7 Phase 2 验收

未携带认证信息：

```text
所有私有业务接口 -> 401
公开健康接口 -> 200
登录/注册/刷新接口按设计返回
```

普通用户：

```text
自身资源 -> 正常
其他用户或其他 workspace 资源 -> 403/404
MCP 管理 -> 403
```

平台管理员：

```text
MCP 管理 -> 正常
敏感字段仍不出现在响应和日志
```

## 6. Phase 3：完成数据模型、迁移和租户隔离

### 6.1 会话归属迁移

新增 Alembic migration 和会话归属模型。迁移必须：

- 可重复检查；
- 支持升级和合理降级；
- 不静默把历史数据归给错误用户；
- 对 legacy 会话记录迁移状态；
- 为 `user_id`、`workspace_id`、`updated_at` 建索引；
- 为会话访问建立必要唯一约束。

### 6.2 数据一致性

检查并修复：

- workspace member；
- knowledge base member；
- document -> knowledge base -> workspace 归属；
- search log；
- audit event；
- chat session 和 citation；
- ingestion job 与 document 状态。

禁止信任客户端提交的 `workspace_id`。必须从已授权资源关系推导或再次验证。

### 6.3 多租户安全测试

至少创建：

```text
用户 A / workspace A / KB A / document A / session A
用户 B / workspace B / KB B / document B / session B
管理员用户
```

覆盖：

- 列表隔离；
- 详情隔离；
- 更新隔离；
- 删除隔离；
- 搜索隔离；
- Chat-RAG 隔离；
- 引用隔离；
- 下载或签名 URL 隔离；
- 会话隔离；
- 统计隔离；
- 记忆隔离。

测试结束后清理数据。

## 7. Phase 4：统一前端认证状态和业务调用

### 7.1 启动顺序

推荐启动状态机：

```text
BOOTING
-> AUTH_RESTORING
-> ANONYMOUS 或 AUTHENTICATED
-> 加载当前用户私有数据
-> READY
```

要求：

- 未完成认证恢复前不请求私有 API；
- 未登录时不运行 SessionManager 私有加载；
- 登录后再加载 workspace、session、KB 和允许的工具；
- 登出后立即清空内存中的私有数据和 UI；
- 切换用户后不得短暂显示上一用户数据。

### 7.2 统一请求客户端

迁移以下直接请求：

```text
sage-core.js 中 sessions/messages/chat
sage-ui.js 中 memory-viz
sage-mcp.js 中 MCP 管理
其他所有直接 axios/fetch 私有请求
```

要求统一使用 `SageAPI`，并编写针对以下情况的测试：

- 正常请求；
- Access Token 失效；
- Refresh 成功；
- Refresh 失败；
- 并发多个 401；
- 登出；
- 网络错误；
- 403 权限不足。

### 7.3 权限驱动 UI

- 普通用户不显示 MCP 管理入口；
- 没有编辑权限时隐藏上传、删除、重建索引操作；
- UI 隐藏不是安全边界，后端必须继续拒绝；
- 403 显示明确提示；
- 401 进入登录流程；
- 不得用失败请求不断探测权限。

## 8. Phase 5：部署 RAG Worker 并完成文档处理闭环

### 8.1 新增 Worker 服务

新增：

```text
systemd/sage-rag-worker.service
```

服务至少包含：

- 正确的 `User`、`Group` 和 `WorkingDirectory`；
- 与 backend 一致的运行环境；
- 明确加载 `.env` 的安全方式；
- `ExecStart` 使用项目实际可用的 `uv run python -m rag.workers.ingestion_worker`；
- `Restart=on-failure` 或合理重启策略；
- 启停超时；
- 标准日志位置或 journald；
- 网络和 PostgreSQL 启动依赖；
- 不把 Secret 写入 unit 文件。

启用并验证：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sage-rag-worker.service
systemctl is-active sage-rag-worker.service
journalctl -u sage-rag-worker.service -n 100 --no-pager
```

### 8.2 Worker 可观测性与可靠性

必须处理：

- Worker 存活和最近心跳；
- job 锁超时；
- Worker 崩溃后的任务恢复；
- 最大重试次数；
- 失败原因；
- 可重试与不可重试错误；
- 幂等处理；
- 重复上传；
- 文档删除期间任务竞争；
- Embedding 或存储失败。

增加不泄露敏感信息的健康/状态检查，或提供运维检查命令。

### 8.3 文档完整闭环

真实验证：

1. 用户登录；
2. 创建或选择 workspace；
3. 创建知识库；
4. 上传 TXT 和 MD；
5. 状态从 `queued/processing` 到 `ready`；
6. chunk 数量大于 0；
7. 搜索可以召回文档内容；
8. Chat-RAG 回答包含真实引用；
9. 引用指向正确 document/chunk；
10. 删除文档后不再被召回；
11. 失败任务可重试并显示失败原因。

## 9. Phase 6：完成 Chat、Chat-RAG 和引用闭环

### 9.1 普通聊天

- 普通聊天也必须认证并绑定用户会话；
- 会话创建、列表、恢复、删除完整可用；
- 页面刷新后只恢复当前用户会话；
- 不得继续使用无归属的全局 checkpoint 列表。

### 9.2 Chat-RAG

- 仅允许选择当前用户有权访问的知识库；
- 后端再次验证每一个 `kb_id`；
- 无权限知识库不得出现在选择器、检索结果、引用或历史记录中；
- 流式和非流式接口权限行为一致；
- RAG 关闭时不发送无意义的 KB 参数；
- RAG 开启但没有 KB 时给出明确提示。

### 9.3 引用

- 引用必须来自真实检索结果；
- 引用包含可展示的文档名、片段和来源标识；
- 不向前端暴露 COS Secret 或永久敏感 URL；
- 下载/预览使用短时授权并再次检查权限；
- 刷新会话后引用仍可恢复；
- 文档删除或权限撤销后引用访问被拒绝。

## 10. Phase 7：生产前端、资源和体验清理

### 10.1 生产菜单

- 移除“企业知识库预览”等调试/过渡入口；
- 主页面作为唯一企业知识库入口；
- 清理失效、重复和无权限菜单；
- 图标按钮增加 title、aria-label 或可见文字。

### 10.2 外部资源

- 将关键运行依赖改为本地构建或可控静态资源；
- 不依赖线上会被 ORB/CSP 阻止的 Highlight.js 文件；
- 检查所有 JS/CSS/font 请求均为 200；
- 建立明确的缓存和版本策略；
- `index.html` 更新后不会长期命中旧资源。

### 10.3 图片和附件

- 历史过期签名 URL 不作为永久消息内容存储；
- 消息中存储对象 key 或资产 ID；
- 展示时由后端鉴权并生成短期 URL；
- 图片加载失败时显示明确占位和重试，不显示浏览器破图；
- 未授权用户不能获得资产 URL。

### 10.4 响应式和可访问性

至少验证：

```text
桌面 1440x1000
平板 768x1024
手机 390x844
```

要求：

- 无横向溢出；
- 模态框在手机可完整操作；
- 键盘可完成登录、关闭、导航和提交；
- 焦点不会掉到模态框后方；
- 对比度和交互状态清晰；
- loading、empty、error、forbidden 状态齐全。

## 11. Phase 8：测试体系和安全回归

### 11.1 前端 E2E 最低测试集

必须新增或重写：

```text
frontend/tests/e2e/anonymous-boundary.spec.js
frontend/tests/e2e/login-modal.spec.js
frontend/tests/e2e/auth-flow.spec.js
frontend/tests/e2e/session-isolation.spec.js
frontend/tests/e2e/knowledge-base.spec.js
frontend/tests/e2e/document-ingestion.spec.js
frontend/tests/e2e/chat-rag-citations.spec.js
frontend/tests/e2e/runtime-errors.spec.js
frontend/tests/e2e/responsive.spec.js
```

关键断言：

- 登录按钮单击后 overlay 数量严格等于 `1`；
- 登录/注册后 overlay 数量严格等于 `0`；
- 页面关键区域可继续点击；
- 未登录页面不包含历史私人数据；
- 用户 A 页面不出现用户 B 数据；
- 文档处理最终进入 ready；
- Chat-RAG 产生真实引用；
- console 无未捕获错误；
- 私有请求没有无限 401/refresh 循环；
- 关键静态资源没有失败。

不得使用“`count() > 0`”代替需要唯一性的断言。

更新：

```json
{
  "scripts": {
    "test": "playwright test",
    "test:e2e": "playwright test",
    "test:e2e:headed": "playwright test --headed"
  }
}
```

### 11.2 后端测试最低集

必须覆盖：

```text
公开与私有 API 边界
认证生命周期
会话归属
workspace 隔离
KB 隔离
document 隔离
search 隔离
Chat-RAG 隔离
引用隔离
记忆隔离
MCP 管理员权限和脱敏
Worker 任务领取、重试、恢复和幂等
数据库迁移
```

### 11.3 安全扫描

运行并记录：

```bash
git diff --check
git grep -nEi 'Bearer[[:space:]]+[A-Za-z0-9._-]+|api[_-]?key|secret|password' -- . \
  ':!*.example*' ':!docs/*' ':!frontend/node_modules/*'
git ls-files backend/.env backend/data/mcp/mcp_servers.json
```

对命中结果人工判断，不得把真实凭证写入报告。

## 12. Phase 9：部署、线上验证和交付

### 12.1 部署前验证

```bash
cd /data/sage/backend
uv lock --check
uv run alembic current
uv run alembic heads
uv run python -m compileall -q main.py api auth middleware rag agents db
uv run pytest -q

cd /data/sage/frontend
npm test

cd /data/sage
git diff --check
```

`alembic current` 必须等于唯一 head。

### 12.2 服务验证

```bash
sudo systemctl restart sage-backend.service
sudo systemctl restart sage-rag-worker.service
systemctl is-active sage-backend.service
systemctl is-active sage-rag-worker.service
journalctl -u sage-backend.service -n 100 --no-pager
journalctl -u sage-rag-worker.service -n 100 --no-pager
```

日志中不得包含 Token、密码、Authorization、MCP Secret 或未处理 traceback。

### 12.3 线上浏览器验收

必须直接针对：

```text
https://lizhiqi.site/sage/
```

运行完整 Playwright，而不是只对 localhost 验收。

至少保存：

- 未登录首页；
- 单一登录模态框；
- 注册成功后的主页面；
- 登录后的会话列表；
- 工作空间与知识库；
- 文档 processing 和 ready；
- Chat-RAG 回答与引用；
- 桌面、平板和手机；
- 全部 E2E 报告。

### 12.4 线上安全验收矩阵

使用无认证、用户 A、用户 B、平台管理员四种身份验证：

| 资源 | 无认证 | 用户 A 自身 | 用户 B 访问 A | 平台管理员 |
|---|---:|---:|---:|---:|
| 会话/消息 | 401 | 200 | 403/404 | 按产品策略 |
| Workspace/KB/文档 | 401 | 200 | 403/404 | 按产品策略 |
| Search/Chat-RAG/引用 | 401 | 200 | 403/404 | 按产品策略 |
| Memory | 401 | 200 | 403/404 | 按产品策略 |
| MCP 管理 | 401 | 403 | 403 | 200 |

旧 `/rag/collections` 等全局接口必须为 `404/410`，不得继续返回业务数据。

## 13. 推荐提交拆分

通过每阶段测试后再提交。推荐：

```text
fix(auth-ui): enforce single login modal lifecycle
fix(security): protect legacy and private API boundaries
feat(sessions): add user and workspace session ownership
refactor(frontend): unify authenticated API client and startup state
feat(worker): deploy and harden RAG ingestion worker
fix(rag): complete tenant-safe ingestion search and citation flow
test(e2e): add production browser and isolation coverage
chore(production): clean assets menus and deployment checks
```

提交前：

- 不得包含 `frontend/node_modules/`、Playwright HTML 报告、截图临时文件或真实 `.env`；
- artifacts 如需提交，只提交脱敏后的文本摘要；
- 不得修改或压缩既有提交历史；
- 未经用户明确授权不得推送远端。

## 14. 完成定义

仅当以下条件全部满足，才可声明本轮返工完成：

- 单击一次登录按钮只产生一个模态框；
- 用户可通过真实 UI 注册、登录、刷新恢复、登出；
- 登录成功后页面没有残留 overlay，所有主操作可点击；
- 未登录用户无法读取任何私人业务数据；
- 用户之间、workspace 之间不存在横向越权；
- 旧全局 RAG API 已退役或安全迁移；
- 会话和 checkpoint 拥有明确且可验证的归属；
- MCP 管理仅平台管理员可用且响应、日志已脱敏；
- Worker 服务存在、启用且稳定运行；
- 文档上传、处理、检索、Chat-RAG、引用、删除完整闭环通过；
- 桌面、平板、手机真实浏览器验收通过；
- 前后端自动化测试全部通过；
- 数据库位于唯一 migration head；
- 服务重启后功能仍通过；
- 无凭证进入 Git、日志、截图或报告；
- 最终 Git 状态只包含本轮预期变更。

“代码存在”“接口可访问”“服务 active”“测试文件已编写”“页面可打开”均不能单独构成完成。

## 15. GLM 5.1 最终报告模板

最终报告必须使用真实数据填写，禁止只写勾选符号。

```markdown
# Sage V4 生产返工完成报告

## 1. 根因与架构处理
- 登录重复模态框根因：
- 未认证数据暴露根因：
- 会话归属方案：
- 旧 RAG API 处理方式：
- MCP 管理权限方案：

## 2. 修改文件
- 文件：
- 修改目的：

## 3. 数据库迁移
- before revision：
- after revision：
- 历史会话处理结果：
- migration 测试结果：

## 4. 服务状态
- sage-backend.service：
- sage-rag-worker.service：
- Worker 处理一份真实文档的 job_id、状态变化和耗时：

## 5. 安全验收矩阵
- 无认证接口测试：
- 用户 A / 用户 B 隔离测试：
- 平台管理员测试：
- 敏感信息扫描结果：

## 6. 浏览器 E2E
- Playwright 测试总数：
- 通过：
- 失败：
- 跳过：
- overlay count 断言结果：
- console/pageerror/requestfailed：
- 桌面/平板/手机结果：

## 7. RAG 完整闭环
- 上传文档：
- processing -> ready：
- chunk 数：
- 检索结果：
- Chat-RAG 引用：
- 删除后不再召回：

## 8. 验证命令原始摘要
- pytest：
- npm test：
- alembic current/heads：
- systemctl：
- git diff --check：
- git status：

## 9. 未完成项
- 若存在，必须逐项写明影响和阻塞原因；不得隐瞒。
```

