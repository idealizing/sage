# Sage 后端压测计划

## 一、压测目标

1. **验证后端接口稳定性**：基础 HTTP 接口在高并发下的响应能力
2. **验证数据库查询性能**：sessions/messages 接口的 PostgreSQL 查询效率
3. **验证 SSE 流式输出稳定性**：长时间流式连接的稳定性、断连处理
4. **验证会话级短期上下文隔离**：session_id/thread_id 的 checkpoint 隔离能力
5. **分析后续优化空间**：Redis 缓存、消息队列等架构改进方向

## 二、测试范围

### 纳入测试

| 层级 | 接口 | 方法 | 测试目的 |
|------|------|------|---------|
| L1 基础服务 | `/` | GET | FastAPI 基础吞吐 |
| L2 数据库查询 | `/api/v1/sessions` | GET | PostgreSQL 查询性能 |
| L3 消息查询 | `/api/v1/sessions/{thread_id}/messages` | GET | Checkpoint 加载性能 |
| L4 Agent 对话 | `/api/v1/chat/completions` | POST | Agent 链路稳定性 |
| L5 SSE 流式 | `/api/v1/chat/completions/stream` | POST | 流式输出稳定性 |
| L6 会话隔离 | check_session_isolation.py | - | 短期上下文隔离验证 |
| L7 长期记忆 | check_session_isolation.py --check-global-memory | - | 全局共享行为验证 |

### 不做高强度压测

- **外部大模型 API**：避免产生额外费用和触发 rate limit
- **Tavily 搜索**：外部服务，不适合压测
- **VLM 图片理解**：高成本 API 调用
- **腾讯云 COS 上传**：外部存储服务

## 三、重要状态隔离说明

### 当前已隔离：会话级短期上下文 / Checkpoint

- LangGraph Checkpointer（`AsyncPostgresSaver`）按 `thread_id` 隔离
- 在 `chat.py` 中通过 `config = {"configurable": {"thread_id": request.session_id}}` 实现
- 每个会话的 checkpoint 存储在 PostgreSQL 表 `checkpoints` 中，按 `thread_id` 区分
- 会话级短期上下文（对话历史）通过 `session_id` / `thread_id` 实现隔离
- **这是本次测试需要重点验证的隔离能力**

### 当前未隔离：长期记忆 Store

- 长期记忆 Store 使用固定 namespace `("memories", "user", "default")`
- `DEFAULT_USER_ID = "default"` 是固定的，所有会话共享
- 这是单用户个人助手场景的设计，**不具备多用户隔离能力**
- **不要把长期记忆共享误判为会话串扰**

### 后续优化：长期记忆多用户隔离改造

需要将长期记忆 namespace 改造为 `user_id` / `tenant_id` 维度：

1. **Namespace 改造**：将 `("memories", "user", "default")` 改为 `("memories", "user", "{user_id}")` 或 `("memories", "{tenant_id}", "{user_id}")`
2. **API 鉴权**：所有 memory CRUD API 必须校验用户身份
3. **检索限定**：记忆检索必须限定 namespace
4. **索引建设**：相关表建立 `user_id` + `memory_id` 或 `namespace` 索引

## 四、测试环境记录项

| 项目 | 记录内容 |
|------|---------|
| 服务器 | CPU / 内存 / 磁盘 |
| 操作系统 | 版本 |
| Python | 版本 |
| PostgreSQL | 版本 / 配置 |
| FastAPI | 版本 |
| 并发配置 | concurrency / total_requests |
| 网络环境 | 本地 / 远程 |
| 数据量 | sessions / messages 数量 |

## 五、测试数据准备

### 使用 seed_test_data.py

```bash
# 生成测试数据
python performance/scripts/seed_test_data.py --sessions 5 --messages-per-session 10

# 清理测试数据
python performance/scripts/seed_test_data.py --cleanup
```

### 数据标记规范

- 所有测试数据带 `perf_test_` 前缀
- metadata 中标记 `performance_test: true`
- 支持安全清理

### 注意事项

- 不要破坏真实数据
- 测试数据使用独立的 session_id
- 清理时只删除带标记的数据

## 六、测试指标

### HTTP 接口指标

| 指标 | 说明 |
|------|------|
| total_requests | 总请求数 |
| success_requests | 成功请求数 |
| failed_requests | 失败请求数 |
| error_rate | 错误率 |
| avg_latency_ms | 平均延迟 |
| min_latency_ms | 最小延迟 |
| max_latency_ms | 最大延迟 |
| p50_latency_ms | 50 分位延迟 |
| p90_latency_ms | 90 分位延迟 |
| p95_latency_ms | 95 分位延迟 |
| p99_latency_ms | 99 分位延迟 |
| qps | 每秒查询数 |

### SSE 流式指标

| 指标 | 说明 |
|------|------|
| total_streams | 总流式连接数 |
| success_streams | 成功连接数 |
| failed_streams | 失败连接数 |
| avg_ttft_ms | 平均首 Token 延迟 |
| p50_ttft_ms | 50 分位首 Token 延迟 |
| p90_ttft_ms | 90 分位首 Token 延迟 |
| p95_ttft_ms | 95 分位首 Token 延迟 |
| p99_ttft_ms | 99 分位首 Token 延迟 |
| avg_total_time_ms | 平均总响应时间 |
| p95_total_time_ms | 95 分位总响应时间 |
| event_count_avg | 平均事件数 |
| disconnect_count | 断连数 |
| error_event_count | 错误事件数 |

### 会话隔离指标

| 指标 | 说明 |
|------|------|
| total_sessions | 测试会话数 |
| passed | 隔离通过数 |
| failed | 隔离失败数 |
| cross_contamination | 串扰数 |
| global_memory_shared | 长期记忆是否全局共享 |

## 七、分层压测设计

### L1: FastAPI 基础服务压测

- **接口**：`GET /`
- **目的**：验证 FastAPI 基础吞吐能力，不涉及数据库
- **并发**：10-50
- **关注指标**：QPS、平均延迟、错误率
- **预期结果**：QPS > 1000，p99 < 50ms，error_rate = 0%
- **命令**：
  ```bash
  python performance/scripts/load_test_httpx.py --endpoint health --concurrency 20 --total-requests 200
  ```

### L2: 数据库查询接口压测

- **接口**：`GET /api/v1/sessions`
- **目的**：验证 PostgreSQL 查询性能
- **并发**：5-20
- **关注指标**：查询延迟、连接池状态
- **预期结果**：p95 < 500ms，error_rate < 1%
- **命令**：
  ```bash
  python performance/scripts/load_test_httpx.py --endpoint sessions --concurrency 10 --total-requests 50
  ```

### L3: 历史消息查询压测

- **接口**：`GET /api/v1/sessions/{thread_id}/messages`
- **目的**：验证 Checkpoint 加载性能
- **并发**：5-10
- **关注指标**：消息加载延迟、数据量影响
- **预期结果**：p95 < 1s（10 条消息），error_rate < 1%
- **命令**：
  ```bash
  python performance/scripts/load_test_httpx.py --endpoint messages --concurrency 5 --total-requests 20
  ```

### L4: 图片上传链路小并发测试

- **接口**：`POST /api/v1/oss/upload`
- **目的**：验证文件上传链路稳定性
- **并发**：2-3（涉及外部 COS 服务）
- **关注指标**：上传成功率、延迟
- **说明**：此接口涉及腾讯云 COS，建议手动测试或 mock 测试
- **预期结果**：上传成功率 > 95%

### L5: Agent 普通对话小并发测试

- **接口**：`POST /api/v1/chat/completions`
- **目的**：验证 Agent 链路稳定性
- **并发**：2-5（避免大模型 API 压力）
- **关注指标**：响应时间、错误率、工具调用失败率
- **预期结果**：成功率 > 90%，无工具调用无限循环
- **命令**：
  ```bash
  python performance/scripts/load_test_httpx.py --endpoint chat --concurrency 3 --total-requests 10
  ```

### L6: SSE 流式接口测试

- **接口**：`POST /api/v1/chat/completions/stream`
- **目的**：验证 SSE 流式稳定性、TTFT
- **并发**：3-5
- **关注指标**：TTFT、完整响应时间、断连处理、错误事件
- **预期结果**：TTFT p95 < 5s，无无限挂起
- **命令**：
  ```bash
  python performance/scripts/load_test_sse.py --endpoint chat_stream --concurrency 3 --total-streams 10
  ```

### L7: 并发会话级短期上下文隔离测试

- **脚本**：`check_session_isolation.py`
- **目的**：验证 session_id/thread_id 隔离能力
- **测试方式**：
  1. 创建 4 个 session (A/B/C/D)
  2. 分别写入临时编号 (AAA111/BBB222/CCC333/DDD444)
  3. 分别追问"我的临时编号是什么？"
  4. 检查回答是否只包含对应 session 的编号
- **关注指标**：是否有跨会话串扰
- **预期结果**：每个 session 只返回自己的编号
- **命令**：
  ```bash
  python performance/scripts/check_session_isolation.py --config performance/config.yaml
  ```

### L8 (可选): 长期记忆全局共享行为验证

- **脚本**：`check_session_isolation.py --check-global-memory`
- **目的**：验证长期记忆是全局共享的（不是失败，而是设计确认）
- **测试方式**：在 session_A 写入一条长期记忆，在 session_B 查询
- **预期结果**：session_B 能读到，标记为 `"global_memory_shared": true`
- **说明**：这是当前单用户设计限制，不标记为压测失败
- **命令**：
  ```bash
  python performance/scripts/check_session_isolation.py --config performance/config.yaml --check-global-memory
  ```

## 八、结果记录模板

### HTTP 接口压测结果

```json
{
  "test_type": "httpx_load_test",
  "endpoint": "health",
  "config": {
    "base_url": "http://127.0.0.1:8888",
    "concurrency": 10,
    "total_requests": 100,
    "timeout_seconds": 60
  },
  "environment": {
    "timestamp": "2026-05-21T10:00:00",
    "python_version": "3.12",
    "os": "Linux"
  },
  "metrics": {
    "total_requests": 100,
    "success_requests": 98,
    "failed_requests": 2,
    "error_rate": 0.02,
    "avg_latency_ms": 12.5,
    "min_latency_ms": 3.2,
    "max_latency_ms": 150.7,
    "p50_latency_ms": 10.1,
    "p90_latency_ms": 25.3,
    "p95_latency_ms": 45.6,
    "p99_latency_ms": 120.3,
    "qps": 85.7
  },
  "errors": [
    {
      "status_code": 500,
      "exception": "ConnectTimeout",
      "count": 2
    }
  ]
}
```

### SSE 流式测试结果

```json
{
  "test_type": "sse_load_test",
  "endpoint": "chat_stream",
  "config": {
    "base_url": "http://127.0.0.1:8888",
    "concurrency": 3,
    "total_streams": 10,
    "max_stream_seconds": 120
  },
  "metrics": {
    "total_streams": 10,
    "success_streams": 9,
    "failed_streams": 1,
    "avg_ttft_ms": 1200.5,
    "p50_ttft_ms": 1000.3,
    "p90_ttft_ms": 2500.7,
    "p95_ttft_ms": 3000.2,
    "p99_ttft_ms": 4500.1,
    "avg_total_time_ms": 15000.0,
    "p95_total_time_ms": 25000.0,
    "event_count_avg": 45.2,
    "disconnect_count": 0,
    "error_event_count": 1
  }
}
```

### 会话隔离测试结果

```json
{
  "test_type": "session_isolation",
  "config": {
    "total_sessions": 4,
    "check_global_memory": false
  },
  "results": [
    {
      "session_id": "perf_test_session_A",
      "marker": "AAA111",
      "write_success": true,
      "read_response_summary": "您的临时编号是 AAA111",
      "contains_own_marker": true,
      "contains_other_markers": false,
      "passed": true
    }
  ],
  "summary": {
    "total_sessions": 4,
    "passed": 4,
    "failed": 0,
    "cross_contamination": 0
  },
  "global_memory_check": null
}
```

## 九、优化方向

### 9.1 数据库优化

1. **索引优化**
   - 检查 `checkpoints.thread_id` 是否有索引，如无则建议添加
   - 建议添加索引 SQL：
     ```sql
     CREATE INDEX IF NOT EXISTS idx_checkpoints_thread_id ON checkpoints(thread_id);
     CREATE INDEX IF NOT EXISTS idx_checkpoint_blobs_thread_id ON checkpoint_blobs(thread_id);
     CREATE INDEX IF NOT EXISTS idx_checkpoint_writes_thread_id ON checkpoint_writes(thread_id);
     ```

2. **分页查询**
   - 当前 `GET /api/v1/sessions/{thread_id}/messages` 无分页参数
   - 建议增加 `limit` 和 `offset` 参数，避免大量消息时内存溢出
   - 示例：`?limit=50&offset=0`

3. **连接池调优**
   - 当前 `AsyncConnectionPool(min_size=1, max_size=10)`
   - 根据压测结果调整连接池大小

### 9.2 Redis 缓存优化

以下为后续架构优化方向，当前项目未接入 Redis：

1. **MCP 工具列表缓存**：避免每次请求重新获取
2. **模型配置缓存**：减少配置读取开销
3. **会话摘要缓存**：加速会话列表查询
4. **热门 session 的 checkpoint 缓存**：减少数据库查询

### 9.3 消息队列优化

以下为后续架构优化方向，当前项目未接入消息队列：

1. **图片理解异步处理**：Kafka / Redis Stream / Celery 异步处理
2. **长文档解析异步处理**：避免阻塞主线程
3. **会话摘要后台计算**：定期更新而非实时计算
4. **记忆图谱计算异步化**：向量计算放后台

### 9.4 Agent 优化

1. **最大迭代次数**：防止 Agent 死循环
2. **工具 timeout**：每个工具调用设置超时
3. **失败重试策略**：指数退避重试
4. **降级方案**：工具不可用时的 fallback
5. **循环检测**：检测重复工具调用模式

### 9.5 SSE 优化

1. **Heartbeat**：定时发送心跳事件，防止连接超时
2. **断连检测**：优化 `is_disconnected()` 检测频率
3. **停止生成**：前端支持中断流式输出
4. **重连机制**：客户端支持断点续传

### 9.6 长期记忆多用户隔离改造

- **当前状态**：namespace = `("memories", "user", "default")` — 全局共享
- **改造方案**：namespace = `("memories", "user", "{user_id}")` 或 `("memories", "{tenant_id}", "{user_id}")`
- **改造要点**：
  1. 所有 memory CRUD API 必须校验用户身份
  2. 记忆检索必须限定 namespace
  3. 相关表建立 `user_id` + `memory_id` 或 `namespace` 索引
  4. 记忆可视化 API 也需要按 namespace 过滤
