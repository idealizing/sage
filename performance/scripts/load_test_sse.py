"""
Sage 后端 SSE 流式接口压测脚本

使用 Python async + httpx 实现 SSE 流式接口测试。
支持并发 SSE 连接、POST 流式接口、自定义 JSON body。

用法:
    python performance/scripts/load_test_sse.py --config performance/config.yaml --endpoint chat_stream
    python performance/scripts/load_test_sse.py --endpoint chat_stream --concurrency 3 --total-streams 10
"""

import argparse
import asyncio
import json
import os
import re
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import yaml


def load_config(config_path: str) -> dict:
    """加载 YAML 配置文件"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_path_params(path: str, path_params: dict | None) -> str:
    """替换路径中的参数占位符"""
    if not path_params:
        return path
    for key, value in path_params.items():
        path = path.replace(f"{{{key}}}", str(value))
    return path


def get_endpoint_config(config: dict, endpoint_name: str) -> dict:
    """获取指定端点的配置"""
    endpoints = config.get("endpoints", {})
    if endpoint_name not in endpoints:
        available = ", ".join(endpoints.keys()) if endpoints else "无"
        print(f"错误: 端点 '{endpoint_name}' 未在配置中找到。可用端点: {available}")
        sys.exit(1)
    return endpoints[endpoint_name]


def build_headers(config: dict) -> dict:
    """构建请求头"""
    headers = dict(config.get("headers", {}))
    auth_config = config.get("auth", {})
    if auth_config.get("enabled"):
        token_env = auth_config.get("token_env", "SAGE_AUTH_TOKEN")
        token = os.environ.get(token_env, "")
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers


def percentile(sorted_values: list[float], p: float) -> float:
    """计算分位数，空列表返回 0"""
    if not sorted_values:
        return 0.0
    idx = int(len(sorted_values) * p / 100)
    idx = min(idx, len(sorted_values) - 1)
    return sorted_values[idx]


def parse_sse_event(line: str) -> dict | None:
    """解析 SSE 事件行"""
    # 格式: data: {...}
    if line.startswith("data: "):
        data_str = line[6:].strip()
        if data_str == "[DONE]":
            return {"type": "done", "raw": "[DONE]"}
        try:
            data = json.loads(data_str)
            return data
        except json.JSONDecodeError:
            return {"type": "unknown", "raw": data_str[:100]}
    return None


async def single_stream(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    headers: dict,
    json_body: dict,
    stream_id: int,
    max_stream_seconds: int,
    semaphore: asyncio.Semaphore,
    stop_event: asyncio.Event,
) -> dict:
    """执行单个 SSE 流式请求"""
    async with semaphore:
        start_time = time.monotonic()
        result = {
            "stream_id": stream_id,
            "success": False,
            "ttft_ms": None,
            "total_time_ms": 0.0,
            "event_count": 0,
            "token_count": 0,
            "tool_start_count": 0,
            "tool_end_count": 0,
            "error_event_count": 0,
            "disconnect": False,
            "error": None,
            "error_type": None,
            "final_done": False,
        }

        try:
            if method.upper() == "POST":
                stream_ctx = client.stream(method, url, headers=headers, json=json_body)
            else:
                stream_ctx = client.stream(method, url, headers=headers)

            async with stream_ctx as response:
                if response.status_code != 200:
                    result["total_time_ms"] = (time.monotonic() - start_time) * 1000
                    result["error"] = f"HTTP {response.status_code}"
                    result["error_type"] = "HTTPError"
                    return result

                buffer = ""
                deadline = start_time + max_stream_seconds

                async for line in response.aiter_lines():
                    if stop_event.is_set():
                        result["disconnect"] = True
                        break

                    if time.monotonic() > deadline:
                        result["disconnect"] = True
                        print(f"  Stream {stream_id}: 超过最大时间 {max_stream_seconds}s，强制断开")
                        break

                    line = line.strip()
                    if not line:
                        continue

                    event = parse_sse_event(line)
                    if event:
                        result["event_count"] += 1

                        # TTFT: 首个有效 token
                        if event.get("type") == "token" and result["ttft_ms"] is None:
                            result["ttft_ms"] = (time.monotonic() - start_time) * 1000
                            result["token_count"] += 1

                        elif event.get("type") == "token":
                            result["token_count"] += 1

                        elif event.get("type") == "tool_start":
                            result["tool_start_count"] += 1

                        elif event.get("type") == "tool_end":
                            result["tool_end_count"] += 1

                        elif event.get("type") == "error":
                            result["error_event_count"] += 1
                            result["error"] = event.get("message", "Unknown error")

                        elif event.get("type") == "done":
                            result["final_done"] = True

                result["total_time_ms"] = (time.monotonic() - start_time) * 1000
                result["success"] = result["final_done"] and result["ttft_ms"] is not None

        except httpx.TimeoutException as e:
            result["total_time_ms"] = (time.monotonic() - start_time) * 1000
            result["error"] = str(e)[:200]
            result["error_type"] = "TimeoutException"
        except httpx.ConnectError as e:
            result["total_time_ms"] = (time.monotonic() - start_time) * 1000
            result["error"] = str(e)[:200]
            result["error_type"] = "ConnectError"
        except asyncio.CancelledError:
            result["disconnect"] = True
            result["total_time_ms"] = (time.monotonic() - start_time) * 1000
        except Exception as e:
            result["total_time_ms"] = (time.monotonic() - start_time) * 1000
            result["error"] = str(e)[:200]
            result["error_type"] = type(e).__name__

        return result


async def run_sse_test(
    base_url: str,
    endpoint_config: dict,
    headers: dict,
    concurrency: int,
    total_streams: int,
    max_stream_seconds: int,
    timeout_seconds: int,
) -> dict:
    """执行 SSE 流式压测"""
    method = endpoint_config.get("method", "POST")
    path = endpoint_config.get("path", "/")
    path_params = endpoint_config.get("path_params")
    json_body = endpoint_config.get("json", {})

    url = base_url.rstrip("/") + resolve_path_params(path, path_params)

    print(f"\n{'='*60}")
    print(f"  SSE 流式压测")
    print(f"  接口: {method} {url}")
    print(f"  并发: {concurrency}  总流数: {total_streams}")
    print(f"  单流最大时间: {max_stream_seconds}s")
    print(f"  连接超时: {timeout_seconds}s")
    print(f"{'='*60}\n")

    semaphore = asyncio.Semaphore(concurrency)
    stop_event = asyncio.Event()

    # Ctrl+C 处理
    def handle_signal(sig, frame):
        print("\n收到中断信号，正在优雅退出...")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)

    results: list[dict] = []
    completed = 0

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        tasks = []

        for stream_id in range(total_streams):
            if stop_event.is_set():
                break

            # 为每个 stream 创建独立的 json_body（防止共享）
            stream_json = dict(json_body)
            # 可选：为每个 stream 生成唯一 session_id
            if "session_id" in stream_json:
                stream_json["session_id"] = f"{stream_json.get('session_id', 'default')}_{stream_id}"

            task = asyncio.create_task(
                single_stream(
                    client, method, url, headers, stream_json,
                    stream_id, max_stream_seconds, semaphore, stop_event
                )
            )
            tasks.append(task)

            # 进度打印
            if (stream_id + 1) % concurrency == 0:
                print(f"  已启动 {stream_id + 1}/{total_streams} 个流...")

        # 等待所有任务
        for coro in asyncio.as_completed(tasks):
            try:
                r = await coro
                results.append(r)
                completed += 1
                if completed % concurrency == 0 or completed == total_streams:
                    print(f"  已完成 {completed}/{total_streams} 个流...")
            except Exception as e:
                results.append({
                    "stream_id": -1,
                    "success": False,
                    "error": str(e)[:200],
                    "error_type": type(e).__name__,
                })

    return compute_sse_metrics(results, method, url)


def compute_sse_metrics(results: list[dict], method: str, url: str) -> dict:
    """计算 SSE 指标"""
    total = len(results)
    if total == 0:
        return {
            "test_type": "sse_load_test",
            "method": method,
            "url": url,
            "metrics": {"total_streams": 0},
        }

    success = sum(1 for r in results if r["success"])
    failed = total - success
    disconnect = sum(1 for r in results if r.get("disconnect"))
    error_event = sum(1 for r in results if r.get("error_event_count", 0) > 0)

    # TTFT 统计（只取成功的）
    ttfts = sorted([r["ttft_ms"] for r in results if r["ttft_ms"] is not None])
    total_times = sorted([r["total_time_ms"] for r in results if r["total_time_ms"] > 0])
    event_counts = [r["event_count"] for r in results if r["event_count"] > 0]

    metrics = {
        "total_streams": total,
        "success_streams": success,
        "failed_streams": failed,
        "disconnect_count": disconnect,
        "error_event_count": error_event,
        "avg_ttft_ms": round(sum(ttfts) / len(ttfts), 2) if ttfts else None,
        "p50_ttft_ms": round(percentile(ttfts, 50), 2) if ttfts else None,
        "p90_ttft_ms": round(percentile(ttfts, 90), 2) if ttfts else None,
        "p95_ttft_ms": round(percentile(ttfts, 95), 2) if ttfts else None,
        "p99_ttft_ms": round(percentile(ttfts, 99), 2) if ttfts else None,
        "avg_total_time_ms": round(sum(total_times) / len(total_times), 2) if total_times else 0.0,
        "p95_total_time_ms": round(percentile(total_times, 95), 2) if total_times else 0.0,
        "event_count_avg": round(sum(event_counts) / len(event_counts), 2) if event_counts else 0,
        "token_count_avg": round(sum(r.get("token_count", 0) for r in results) / total, 2),
        "tool_start_count_total": sum(r.get("tool_start_count", 0) for r in results),
        "tool_end_count_total": sum(r.get("tool_end_count", 0) for r in results),
    }

    # 错误样例
    error_samples: list[dict] = []
    for r in results:
        if r.get("error"):
            error_samples.append({
                "stream_id": r.get("stream_id"),
                "error_type": r.get("error_type", "Unknown"),
                "error": r.get("error")[:100],
            })
    error_samples = error_samples[:5]

    return {
        "test_type": "sse_load_test",
        "method": method,
        "url": url,
        "metrics": metrics,
        "error_samples": error_samples if error_samples else None,
    }


def print_sse_report(report: dict) -> None:
    """打印 SSE 报告"""
    metrics = report.get("metrics", {})
    print(f"\n{'='*60}")
    print(f"  SSE 流式压测结果: {report.get('method', 'N/A')} {report.get('url', 'N/A')}")
    print(f"{'='*60}")
    print(f"  总流数:       {metrics.get('total_streams', 0)}")
    print(f"  成功流数:     {metrics.get('success_streams', 0)}")
    print(f"  失败流数:     {metrics.get('failed_streams', 0)}")
    print(f"  断连数:       {metrics.get('disconnect_count', 0)}")
    print(f"  错误事件数:   {metrics.get('error_event_count', 0)}")
    print(f"{'─'*60}")
    ttft = metrics.get("avg_ttft_ms")
    if ttft:
        print(f"  平均 TTFT:    {ttft:.2f} ms")
        print(f"  P50 TTFT:     {metrics.get('p50_ttft_ms', 0):.2f} ms")
        print(f"  P90 TTFT:     {metrics.get('p90_ttft_ms', 0):.2f} ms")
        print(f"  P95 TTFT:     {metrics.get('p95_ttft_ms', 0):.2f} ms")
        print(f"  P99 TTFT:     {metrics.get('p99_ttft_ms', 0):.2f} ms")
    else:
        print(f"  TTFT:         无有效数据")
    print(f"{'─'*60}")
    print(f"  平均总时间:   {metrics.get('avg_total_time_ms', 0):.2f} ms")
    print(f"  P95 总时间:   {metrics.get('p95_total_time_ms', 0):.2f} ms")
    print(f"  平均事件数:   {metrics.get('event_count_avg', 0)}")
    print(f"  平均 Token数: {metrics.get('token_count_avg', 0)}")
    print(f"  工具启动数:   {metrics.get('tool_start_count_total', 0)}")
    print(f"  工具结束数:   {metrics.get('tool_end_count_total', 0)}")
    print(f"{'─'*60}")

    errors = report.get("error_samples")
    if errors:
        print(f"  错误样例:")
        for e in errors:
            print(f"    - Stream {e.get('stream_id', 'N/A')} | {e.get('error_type', 'Unknown')}")
            print(f"      详情: {e.get('error', '')}")
    print(f"{'='*60}\n")


def save_report(report: dict, output_dir: str, endpoint_name: str) -> str:
    """保存 JSON 报告"""
    report_dir = Path(output_dir)
    report_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"sse_{endpoint_name}_{timestamp}.json"
    filepath = report_dir / filename

    report["timestamp"] = datetime.now().isoformat()

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return str(filepath)


def main():
    parser = argparse.ArgumentParser(description="Sage 后端 SSE 流式接口压测")
    parser.add_argument("--config", default="performance/config.yaml", help="配置文件路径")
    parser.add_argument("--endpoint", default="chat_stream", help="测试端点名称")
    parser.add_argument("--concurrency", type=int, default=None, help="并发连接数")
    parser.add_argument("--total-streams", type=int, default=None, help="总流式请求数")
    parser.add_argument("--max-stream-seconds", type=int, default=None, help="单流最大时间（秒）")
    parser.add_argument("--timeout-seconds", type=int, default=None, help="连接超时（秒）")
    args = parser.parse_args()

    # 加载配置
    config = load_config(args.config)
    endpoint_config = get_endpoint_config(config, args.endpoint)
    headers = build_headers(config)

    base_url = config.get("base_url", "http://127.0.0.1:8888")
    sse_config = config.get("sse", {})
    report_config = config.get("report", {})

    # 命令行参数覆盖
    concurrency = args.concurrency or sse_config.get("concurrency", 3)
    total_streams = args.total_streams or sse_config.get("total_streams", 10)
    max_stream_seconds = args.max_stream_seconds or sse_config.get("max_stream_seconds", 120)
    timeout_seconds = args.timeout_seconds or sse_config.get("timeout_seconds", 150)

    # 执行压测
    report = asyncio.run(
        run_sse_test(
            base_url=base_url,
            endpoint_config=endpoint_config,
            headers=headers,
            concurrency=concurrency,
            total_streams=total_streams,
            max_stream_seconds=max_stream_seconds,
            timeout_seconds=timeout_seconds,
        )
    )

    # 打印报告
    print_sse_report(report)

    # 保存报告（output_dir 相对于配置文件目录解析）
    output_dir = report_config.get("output_dir", "reports")
    config_dir = Path(args.config).parent.resolve()
    if not Path(output_dir).is_absolute():
        output_dir = str(config_dir / output_dir)
    filepath = save_report(report, output_dir, args.endpoint)
    print(f"报告已保存: {filepath}")


if __name__ == "__main__":
    main()