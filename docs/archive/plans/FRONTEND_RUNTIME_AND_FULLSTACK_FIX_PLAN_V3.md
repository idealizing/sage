# Sage 前端运行时与企业 RAG 完整修复计划 V3

> 执行对象：GLM 5.1  
> 项目目录：`/data/sage`  
> 线上入口：`https://lizhiqi.site/sage/`  
> 当前最高优先级缺陷：用户点击“登录”按钮没有任何反应  
> 参考文档：
> - `docs/RAG_ENTERPRISE_REWORK_DELIVERY.md`
> - `docs/RAG_FULLSTACK_DELIVERY_PLAN_V2.md`

## 1. 任务目标

修复 Sage 当前前端运行时问题，并完成企业 RAG 的真实浏览器端交付。

本轮首要验收条件：

```text
打开 https://lizhiqi.site/sage/
点击右上角“登录”
登录/注册模态框必须立即可见
```

在该条件通过前，不得继续声称前端、认证或企业 RAG 已完成。

## 2. 当前真实状态

### 2.1 已确认事实

- 后端 Sage 服务处于 active。
- 当前数据库 revision 为 `stage7_audit_security (head)`。
- 线上注册、登录和 Token 流程通过 API 级验证：

```text
POST /sage/api/v1/auth/register -> 201
POST /sage/api/v1/auth/login -> 200
GET  /sage/api/v1/auth/me -> 200
POST /sage/api/v1/auth/refresh -> 200
POST /sage/api/v1/auth/logout -> 200
登出后 refresh -> 401
```

- 线上 HTML 包含登录按钮：

```html
<button id="sage-login-btn" onclick="SageUI.showLoginModal()">登录</button>
```

- 线上 `sage-ui.js` 包含 `window.SageUI.showLoginModal`。
- `node --check` 对 `sage-ui.js` 和 `sage-auth.js` 通过。
- 用户使用真实浏览器点击登录按钮仍无反应。

### 2.2 结论

API 成功、静态文件存在和 JavaScript 语法通过，不能证明浏览器功能可用。

当前问题必须通过真实浏览器运行时诊断，可能原因包括但不限于：

- 其他脚本在 `sage-ui.js` 加载前抛出异常，导致后续脚本未执行。
- `SageUI` 被其他代码覆盖。
- 内联 `onclick` 被 CSP、浏览器策略或运行时作用域影响。
- 登录按钮被透明元素覆盖，点击没有落到按钮。
- 按钮事件触发，但模态框被其他元素遮挡、立即关闭或 CSS 隐藏。
- 浏览器继续使用旧缓存或 Service Worker 资源。
- 桌面端、移动端或特定浏览器行为不同。

不得继续猜测原因。必须捕获浏览器控制台、网络请求、DOM 状态和点击事件。

## 3. 当前工作区保护要求

当前存在大量未提交修改，全部必须保留并在现状上继续完善：

```text
M  backend/api/v1/auth.py
M  backend/static/admin/knowledge-base.html
M  frontend/css/sage.css
M  frontend/index.html
M  frontend/js/sage-knowledge.js
M  frontend/js/sage-ui.js
?? docs/
?? frontend/js/sage-auth.js
?? frontend/js/sage-chat-rag.js
?? frontend/js/sage-citations.js
?? frontend/js/sage-workspaces.js
```

禁止：

- `git reset --hard`
- `git checkout -- <file>`
- 覆盖式恢复文件
- 删除已有未提交文件
- 回退用户或其他 Agent 的修改

执行前必须运行并保存：

```bash
git status --short
git diff --stat
```

## 4. 强制执行规则

1. 首先复现“点击登录无反应”，然后修复。
2. 必须安装或使用真实浏览器自动化工具，推荐 Playwright。
3. 必须捕获：
   - 浏览器 console error；
   - page error；
   - 请求失败；
   - 点击前后 DOM；
   - 登录按钮坐标和遮挡元素；
   - 模态框可见状态。
4. 不得仅使用 `curl`、`node --check`、文件搜索作为前端验收。
5. 禁止使用内联 `onclick` 作为关键交互的唯一绑定方式。
6. 页面初始化中的非关键模块失败不得阻止登录、主题、基础导航。
7. 所有关键初始化错误必须记录到 console，并在开发模式可见。
8. 每修复一个问题后立即运行浏览器 E2E。
9. 不得用孤立管理页代替 `/sage/` 主前端。
10. 不得推送远端，不得提交真实凭证。

## 5. Phase F0：建立浏览器运行时诊断基线

### 5.1 安装 E2E 工具

优先在项目中建立独立浏览器测试目录：

```text
frontend/tests/e2e/
├── login.spec.js
├── auth-flow.spec.js
├── knowledge-base.spec.js
└── chat-rag.spec.js
```

可选择：

- Playwright；
- 或项目环境中已存在的等价浏览器自动化工具。

不得只编写测试文件而不运行浏览器。

### 5.2 首个诊断脚本

脚本必须：

1. 打开 `https://lizhiqi.site/sage/`。
2. 监听 `console`、`pageerror`、`requestfailed`。
3. 等待登录按钮可见。
4. 检查按钮：
   - `getBoundingClientRect()`；
   - `pointer-events`；
   - `display`；
   - `visibility`；
   - `opacity`；
   - `document.elementFromPoint()`。
5. 点击登录按钮。
6. 检查 `.sage-modal-overlay` 是否存在且可见。
7. 保存点击前后截图。
8. 输出所有浏览器错误。

### 5.3 必须回答的问题

- `typeof window.SageUI` 是什么？
- `typeof window.SageUI?.showLoginModal` 是什么？
- 登录按钮点击事件是否触发？
- 点击位置最上层元素是谁？
- 点击后 DOM 是否出现 `.sage-modal-overlay`？
- 如果出现，computed style 是否可见？
- 页面加载期间第一个 JavaScript 错误是什么？

### 5.4 Phase F0 验收

必须提供真实运行输出，不接受推测。

## 6. Phase F1：修复登录按钮与前端初始化

### 6.1 移除关键交互的内联事件依赖

将登录、登出和其他关键按钮改为统一初始化绑定：

```javascript
document.getElementById('sage-login-btn')
  ?.addEventListener('click', () => SageUI.showLoginModal());
```

要求：

- 绑定逻辑必须在 DOM ready 后执行。
- 重复初始化不得重复绑定。
- 登录函数缺失时输出明确错误。
- 保留渐进增强能力，不能因一个工具模块异常导致登录失效。

### 6.2 重构应用初始化

当前 `frontend/js/sage.js` 中任何一步异常都可能终止后续初始化。

改为独立初始化和错误隔离，例如：

```javascript
await initializeFeature('theme', () => SageUI.Theme.init());
await initializeFeature('auth', () => SageAuth.init());
await initializeFeature('chat', () => SageUI.Chat.init());
```

要求：

- Auth 和基础 UI 优先初始化。
- Session、Memory、MCP、RAG 等模块失败不得阻止登录。
- 初始化失败必须记录模块名和异常。
- 页面必须有可查询的初始化状态。

### 6.3 登录模态框要求

- 点击登录后 500ms 内模态框可见。
- 模态框可通过遮罩和明确关闭按钮关闭。
- 默认聚焦用户名输入框。
- Enter 提交登录。
- 注册流程不依赖原生 `prompt()`。
- 登录和注册按钮提交期间显示 loading 并防止重复提交。
- API 错误显示在模态框内。
- 首次使用明确引导注册。

### 6.4 缓存和资源版本

- 使用统一版本号或内容哈希。
- 禁止手工维护多个不一致的 `?v=`。
- `index.html` 必须使用 `Cache-Control: no-cache`。
- JS/CSS 更新后浏览器必须获取新资源。
- 检查是否存在 Service Worker；如存在，必须正确更新或清理。

### 6.5 Phase F1 浏览器验收

```text
登录按钮可见
点击按钮
模态框可见
用户名输入框获得焦点
无 console error
```

必须在至少桌面宽度和移动宽度各验证一次。

## 7. Phase F2：完成真实认证浏览器闭环

### 7.1 注册

浏览器测试必须完成：

1. 打开登录模态框。
2. 切换或点击注册。
3. 填写用户名、显示名称、密码。
4. 提交注册。
5. 自动登录。
6. 页面显示当前用户。

### 7.2 登录

浏览器测试必须完成：

1. 使用已注册账号登录。
2. Header 从登录按钮切换为用户信息。
3. 调用 `/auth/me` 成功。
4. 页面刷新后状态正确恢复。

### 7.3 Token 刷新与登出

- Access Token 失效时，使用 HttpOnly Refresh Cookie 自动刷新。
- Refresh 请求不得要求前端读取 Cookie。
- 登出必须携带 Access Token 并撤销 Refresh Token。
- 登出后用户区域恢复为登录按钮。
- 登出后的旧 Refresh Token 不可使用。

### 7.4 安全要求

- 不在 localStorage 保存 Refresh Token。
- 密码不写入日志、DOM 属性或 localStorage。
- 不创建公开默认账号和默认密码。
- E2E 测试用户完成后清理。

### 7.5 Phase F2 验收

必须提供浏览器 E2E 测试结果，而不是 API curl 结果。

## 8. Phase F3：修复全局前端运行时稳定性

### 8.1 审查所有脚本

检查加载顺序和全局依赖：

```text
sage-auth.js
sage-workspaces.js
sage-citations.js
sage-chat-rag.js
sage-core.js
sage-mcp.js
sage-knowledge.js
sage-memory.js
sage-tools.js
sage-ui.js
sage.js
```

要求：

- 明确每个模块依赖。
- 禁止隐式依赖尚未加载的全局变量。
- 禁止模块加载时立即执行需要 DOM 或其他模块的逻辑。
- 所有初始化统一由主入口协调。
- 单模块失败不导致整页功能失效。

### 8.2 消除运行时错误

E2E 打开页面后：

- 不得出现 `ReferenceError`。
- 不得出现未捕获 Promise rejection。
- 不得出现 404 JS/CSS。
- 不得出现无限 401 请求循环。
- 不得出现重复事件绑定。

### 8.3 验收

浏览器保持页面运行 60 秒，切换所有工具面板，无未捕获错误。

## 9. Phase F4：完善企业知识库主前端

在登录真正可用后，继续完成：

1. 登录后自动加载 workspace。
2. 主知识库面板使用新版 workspace/KB API。
3. 用户无需手填 ID。
4. 支持创建 KB、上传文档、状态轮询、重试、重建索引和删除。
5. 权限不足操作隐藏，并由后端再次拒绝。
6. 401 不得形成无限刷新或请求循环。
7. 错误必须展示给用户。

### 浏览器验收

- 注册并登录。
- 创建 workspace。
- 创建知识库。
- 上传 TXT/MD 文档。
- 等待文档进入 ready 或明确 failed。
- 刷新页面后状态仍正确。

## 10. Phase F5：完善 Chat-RAG 与引用

1. 主聊天界面可以选择允许访问的知识库。
2. 文档问题触发企业 RAG。
3. 普通聊天不强制触发 RAG。
4. 回答展示真实引用卡片。
5. 引用可追溯到文档和 chunk。
6. 刷新页面恢复会话和引用。
7. 无权限 KB 不得出现在选择器或检索结果中。

### 浏览器验收

- 登录用户对上传文档提问。
- 获得回答和引用。
- 刷新后引用仍存在。

## 11. Phase F6：服务、部署与线上验收

### 服务检查

```bash
systemctl is-active sage-backend.service
systemctl is-active sage-rag-worker.service
```

如果 Worker 尚未部署，不得声明文档全链路完成。

### 数据库检查

```bash
cd /data/sage/backend
uv run alembic current
uv run alembic heads
```

current 必须等于 head。

### Nginx 检查

```bash
docker exec blog-nginx nginx -t
curl -fsS https://lizhiqi.site/sage/
curl -fsS https://lizhiqi.site/sage/js/sage-ui.js
```

### 线上浏览器验收

必须直接针对：

```text
https://lizhiqi.site/sage/
```

运行完整 E2E，不得只对 localhost 验收。

## 12. 必须新增的自动化测试

最低要求：

```text
frontend/tests/e2e/login-modal.spec.js
frontend/tests/e2e/auth-flow.spec.js
frontend/tests/e2e/runtime-errors.spec.js
frontend/tests/e2e/knowledge-base.spec.js
frontend/tests/e2e/chat-rag.spec.js
```

### `login-modal.spec.js`

必须断言：

- 登录按钮可点击。
- 点击后模态框可见。
- 输入框可编辑。
- 没有 page error。

### `auth-flow.spec.js`

必须断言：

- 注册成功。
- 自动登录成功。
- 刷新后保持登录。
- 登出成功。

### `runtime-errors.spec.js`

必须断言：

- 页面初始化无未捕获异常。
- 所有关键静态资源返回 200。
- 切换工具面板无异常。

### `knowledge-base.spec.js`

必须断言：

- Workspace 和 KB 数据来自真实 API。
- 创建 KB 和上传文档可见。
- 权限状态正确。

### `chat-rag.spec.js`

必须断言：

- 知识库选择器可用。
- 文档问题产生引用。

## 13. 最终验证命令

### 前端

```bash
node --check frontend/js/sage-auth.js
node --check frontend/js/sage-ui.js
node --check frontend/js/sage-knowledge.js
```

### 后端

```bash
cd /data/sage/backend
uv lock --check
uv run python -m compileall -q main.py api auth middleware rag agents db
uv run pytest -q
```

### Git

```bash
cd /data/sage
git diff --check
git status --short
```

### 浏览器

运行全部 E2E 测试，并提供：

- 测试数量；
- 通过数量；
- 失败数量；
- 登录按钮点击前后截图；
- console/page error 记录。

## 14. 完成定义

仅当以下条件全部满足时，才可以声明完成：

- 用户真实浏览器点击登录按钮后模态框可见。
- 用户可以通过 UI 注册、登录、刷新和登出。
- 页面初始化无未捕获 JavaScript 错误。
- 企业知识库从主前端可操作。
- 文档上传到检索链路可用。
- Chat-RAG 和引用可用。
- 权限隔离测试通过。
- 后端与 Worker 正常运行。
- 数据库 revision 等于 head。
- 线上 `/sage/` 浏览器 E2E 全部通过。
- 所有自动化测试通过。
- 工作区最终干净。

API 返回成功、代码文件存在、JavaScript 语法通过、页面能打开，均不能单独构成完成。

## 15. GLM 5.1 最终报告格式

```markdown
# Sage 前端运行时与全栈修复完成报告

## 登录无反应根因
- 实际浏览器错误：
- 遮挡/事件/初始化诊断：
- 修复方式：

## 浏览器 E2E
- 登录按钮点击：
- 注册：
- 登录：
- 刷新：
- 登出：
- Console/Page errors：
- 截图路径：

## 企业知识库
- Workspace：
- KB：
- 文档上传与 Worker：
- 检索：

## Chat-RAG
- Agent 检索：
- 引用：
- 会话恢复：

## 服务与部署
- Backend：
- Worker：
- Database revision：
- Nginx：
- 线上 URL：

## 自动化测试
- 后端：
- 浏览器：

## Git 提交
- `<sha> <message>`

## 未完成事项和剩余风险
- 必须如实列出。
```
