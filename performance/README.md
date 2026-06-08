# Sage 后端压测方案

本目录包含 Sage 项目的后端性能测试脚本和配置。

## 重要说明

### 状态隔离测试重点

本次压测需要明确区分两类状态：

| 状态类型 | 隔离方式 | 当前状态 |
|---------|---------|---------|
| 会话级短期上下文 | session_id / thread_id | **已隔离** |
| LangGraph Checkpoint | thread_id | **已隔离** |
| 长期记忆 Store | namespace | **全局共享** |

**注意**：
- 会话隔离测试验证的是 `session_id` / `thread_id` 对应的短期上下文隔离
- 长期记忆 Store 当前是全局共享的（单用户个人助手场景设计）
- 不要把长期记忆共享误判为会话串扰

## 快速开始

### 1. 安装依赖

```bash
pip install -r performance/requirements.txt
```

### 2. 启动后端服务

```bash
cd /data/sage
./start.sh
# 或手动启动
cd backend && uv run uvicorn main:app --host 0.0.0.0 --port 8888
```

### 3. 复制并修改配置

```bash
cp performance/config.example.yaml performance/config.yaml
```

编辑 `config.yaml`，根据需要修改：
- `base_url`: 后端服务地址
- `session_id`: 测试用的会话 ID
- 如需鉴权，设置 `auth.enabled: true` 并配置 `token_env`

### 4. 配置数据库连接（用于 seed_test_data.py）

在 `backend/.env` 中确保设置了数据库连接参数：
```env
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password
POSTGRES_DB=chat_agent_db
```

**注意**: 不要在 `config.yaml` 中写入任何真实密钥。

## 脚本使用方法

### 基础接口压测

```bash
# 健康检查接口（GET /）
python performance/scripts/load_test_httpx.py --config performance/config.yaml --endpoint health

# sessions 接口（数据库查询测试）
python performance/scripts/load_test_httpx.py --config performance/config.yaml --endpoint sessions

# messages 接口（需要先配置 session_id）
python performance/scripts/load_test_httpx.py --config performance/config.yaml --endpoint messages
```

### 自定义参数压测

```bash
# 自定义并发数和请求数
python performance/scripts/load_test_httpx.py \
    --config performance/config.yaml \
    --endpoint health \
    --concurrency 20 \
    --total-requests 200

# chat 接口小并发测试（注意：会调用大模型 API）
python performance/scripts/load_test_httpx.py \
    --config performance/config.yaml \
    --endpoint chat \
    --concurrency 3 \
    --total-requests 10
```

### SSE 流式接口测试

```bash
# 基础 SSE 测试
python performance/scripts/load_test_sse.py \
    --config performance/config.yaml \
    --endpoint chat_stream

# 自定义参数
python performance/scripts/load_test_sse.py \
    --config performance/config.yaml \
    --endpoint chat_stream \
    --concurrency 3 \
    --total-streams 10 \
    --max-stream-seconds 60
```

### 会话隔离测试

```bash
# 验证 session_id/thread_id 短期上下文隔离
python performance/scripts/check_session_isolation.py --config performance/config.yaml

# 验证长期记忆全局共享行为（可选）
python performance/scripts/check_session_isolation.py \
    --config performance/config.yaml \
    --check-global-memory
```

### 测试数据生成

```bash
# 生成测试数据
python performance/scripts/seed_test_data.py \
    --sessions 5 \
    --messages-per-session 10

# 清理测试数据
python performance/scripts/seed_test_data.py --cleanup
```

## 查看测试报告

测试报告保存在 `performance/reports/` 目录下，文件名格式为：
- `httpx_{endpoint}_{timestamp}.json`
- `sse_{endpoint}_{timestamp}.json`
- `session_isolation_{timestamp}.json`

```bash
# 查看最新报告
ls -lt performance/reports/ | head -5

# 查看 JSON 报告内容
cat performance/reports/httpx_health_*.json | jq .
```

## 命令行参数

### load_test_httpx.py

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--config` | 配置文件路径 | `performance/config.yaml` |
| `--endpoint` | 测试端点名称 | `health` |
| `--concurrency` | 并发数 | 从配置文件读取 |
| `--total-requests` | 总请求数 | 从配置文件读取 |
| `--duration-seconds` | 持续时间（秒） | 从配置文件读取 |
| `--timeout-seconds` | 请求超时（秒） | 从配置文件读取 |

### load_test_sse.py

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--config` | 配置文件路径 | `performance/config.yaml` |
| `--endpoint` | 测试端点名称 | `chat_stream` |
| `--concurrency` | 并发连接数 | 从配置文件读取 |
| `--total-streams` | 总流式请求数 | 从配置文件读取 |
| `--max-stream-seconds` | 单流最大时间（秒） | 从配置文件读取 |
| `--timeout-seconds` | 请求超时（秒） | 从配置文件读取 |

### check_session_isolation.py

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--config` | 配置文件路径 | `performance/config.yaml` |
| `--check-global-memory` | 验证长期记忆全局共享 | `False` |

## 注意事项

1. **外部 API 调用**
   - chat 和 chat_stream 接口会调用外部大模型 API
   - 建议小并发测试（concurrency ≤ 5）
   - 避免产生额外 API 费用

2. **数据库安全**
   - seed_test_data.py 会直接操作数据库
   - 测试数据带有 `perf_test_` 前缀标记
   - 使用 `--cleanup` 可安全清理测试数据

3. **长期记忆隔离**
   - 当前长期记忆库是全局共享的
   - 不具备用户级隔离能力
   - 会话隔离测试验证的是 session_id/thread_id 短期上下文隔离

4. **密钥管理**
   - 不要在配置文件中写入任何真实密钥
   - 使用环境变量传递敏感信息
   - 如需鉴权，设置 `auth.enabled: true` 并配置 `token_env`

## 最小压测闭环

```bash
# 1. 确保服务运行
curl http://127.0.0.1:8888/

# 2. 健康检查压测
python performance/scripts/load_test_httpx.py --endpoint health --concurrency 10 --total-requests 50

# 3. sessions 压测
python performance/scripts/load_test_httpx.py --endpoint sessions --concurrency 5 --total-requests 20

# 4. SSE 流式测试（小并发）
python performance/scripts/load_test_sse.py --endpoint chat_stream --concurrency 2 --total-streams 5

# 5. 会话隔离测试
python performance/scripts/check_session_isolation.py --config performance/config.yaml

# 6. 查看报告
ls -lt performance/reports/
```

## 后续优化建议

详见 [performance_test_plan.md](performance_test_plan.md) 中的优化方向章节。
