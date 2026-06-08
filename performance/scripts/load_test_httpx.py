"""
Sage 后端 HTTP 接口压测脚本

使用 Python async + httpx 实现普通 HTTP 接口压测。
支持从 config.yaml 读取配置，支持命令行参数覆盖。

用法:
    python performance/scripts/load_test_httpx.py --config performance/config.yaml --endpoint health
    python performance/scripts/load_test_httpx.py --endpoint sessions --concurrency 20 --total-requests 200
"""

import argparse
import asyncio
import json
import os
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


async def single_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    headers: dict,
    json_body: dict | None,
    semaphore: asyncio.Semaphore,
) -> dict:
    """执行单个请求，返回结果字典"""
    async with semaphore:
        start = time.monotonic()
        result = {
            "success": False,
            "status_code": None,
            "latency_ms": 0.0,
            "error": None,
            "error_type": None,
        }
        try:
            if method.upper() == "GET":
                resp = await client.get(url, headers=headers)
            elif method.upper() == "POST":
                resp = await client.post(url, headers=headers, json=json_body)
            else:
                resp = await client.request(method, url, headers=headers, json=json_body)

            elapsed = (time.monotonic() - start) * 1000
            result["status_code"] = resp.status_code
            result["latency_ms"] = elapsed
            result["success"] = 200 <= resp.status_code < 400

            if not result["success"]:
                try:
                    body = resp.json()
                    result["error"] = str(body.get("detail", resp.text))[:200]
                except Exception:
                    result["error"] = resp.text[:200] if resp.text else f"HTTP {resp.status_code}"

        except httpx.TimeoutException as e:
            elapsed = (time.monotonic() - start) * 1000
            result["latency_ms"] = elapsed
            result["error"] = str(e)[:200]
            result["error_type"] = "TimeoutException"
        except httpx.ConnectError as e:
            elapsed = (time.monotonic() - start) * 1000
            result["latency_ms"] = elapsed
            result["error"] = str(e)[:200]
            result["error_type"] = "ConnectError"
        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            result["latency_ms"] = elapsed
            result["error"] = str(e)[:200]
            result["error_type"] = type(e).__name__

        return result


async def run_load_test(
    base_url: str,
    endpoint_config: dict,
    headers: dict,
    concurrency: int,
    total_requests: int,
    duration_seconds: int | None,
    timeout_seconds: int,
) -> dict:
    """执行压测主逻辑"""
    method = endpoint_config.get("method", "GET")
    path = endpoint_config.get("path", "/")
    path_params = endpoint_config.get("path_params")
    json_body = endpoint_config.get("json")

    url = base_url.rstrip("/") + resolve_path_params(path, path_params)

    print(f"\n{'='*60}")
    print(f"  HTTP 压测")
    print(f"  接口: {method} {url}")
    print(f"  并发: {concurrency}  总请求: {total_requests}")
    if duration_seconds:
        print(f"  持续时间: {duration_seconds}s")
    print(f"  超时: {timeout_seconds}s")
    print(f"{'='*60}\n")

    semaphore = asyncio.Semaphore(concurrency)
    results: list[dict] = []

    # 停止信号
    stop_event = asyncio.Event()

    def handle_signal(sig, frame):
        print("\n收到中断信号，正在优雅退出...")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        tasks = []

        if duration_seconds:
            # 持续时间模式
            deadline = time.monotonic() + duration_seconds
            request_count = 0

            while time.monotonic() < deadline and not stop_event.is_set():
                # 计算还能发多少请求
                remaining = total_requests - request_count if total_requests else float("inf")
                batch_size = min(concurrency, int(remaining))

                if batch_size <= 0:
                    break

                batch_tasks = [
                    single_request(client, method, url, headers, json_body, semaphore)
                    for _ in range(batch_size)
                ]
                batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

                for r in batch_results:
                    if isinstance(r, Exception):
                        results.append({
                            "success": False,
                            "status_code": None,
                            "latency_ms": 0.0,
                            "error": str(r)[:200],
                            "error_type": type(r).__name__,
                        })
                    else:
                        results.append(r)

                request_count += batch_size

                # 简短进度
                done = len(results)
                if done % max(1, concurrency * 5) == 0:
                    print(f"  进度: {done} 请求已完成...")
        else:
            # 总请求数模式
            for i in range(0, total_requests, concurrency):
                if stop_event.is_set():
                    break

                batch_size = min(concurrency, total_requests - i)
                batch_tasks = [
                    single_request(client, method, url, headers, json_body, semaphore)
                    for _ in range(batch_size)
                ]
                batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

                for r in batch_results:
                    if isinstance(r, Exception):
                        results.append({
                            "success": False,
                            "status_code": None,
                            "latency_ms": 0.0,
                            "error": str(r)[:200],
                            "error_type": type(r).__name__,
                        })
                    else:
                        results.append(r)

                done = len(results)
                if done % max(1, concurrency * 5) == 0:
                    print(f"  进度: {done}/{total_requests} 请求已完成...")

    return compute_metrics(results, method, url)


def compute_metrics(results: list[dict], method: str, url: str) -> dict:
    """计算压测指标"""
    total = len(results)
    if total == 0:
        return {
            "test_type": "httpx_load_test",
            "method": method,
            "url": url,
            "metrics": {"total_requests": 0},
        }

    success = sum(1 for r in results if r["success"])
    failed = total - success
    error_rate = failed / total if total > 0 else 0.0

    latencies = sorted([r["latency_ms"] for r in results if r["latency_ms"] > 0])
    total_time_s = sum(r["latency_ms"] for r in results) / 1000.0
    qps = total / total_time_s if total_time_s > 0 else 0.0

    # 错误统计
    error_summary: dict[str, Any] = {}
    error_samples: list[dict] = []
    for r in results:
        if not r["success"]:
            key = f"{r.get('status_code', 'N/A')}_{r.get('error_type', 'Unknown')}"
            if key not in error_summary:
                error_summary[key] = {
                    "status_code": r.get("status_code"),
                    "exception": r.get("error_type", "Unknown"),
                    "count": 0,
                    "sample_error": r.get("error", "")[:100],
                }
            error_summary[key]["count"] += 1

    # 取前 3 种错误样例
    for key in list(error_summary.keys())[:3]:
        error_samples.append(error_summary[key])

    metrics = {
        "total_requests": total,
        "success_requests": success,
        "failed_requests": failed,
        "error_rate": round(error_rate, 4),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "min_latency_ms": round(latencies[0], 2) if latencies else 0.0,
        "max_latency_ms": round(latencies[-1], 2) if latencies else 0.0,
        "p50_latency_ms": round(percentile(latencies, 50), 2),
        "p90_latency_ms": round(percentile(latencies, 90), 2),
        "p95_latency_ms": round(percentile(latencies, 95), 2),
        "p99_latency_ms": round(percentile(latencies, 99), 2),
        "qps": round(qps, 2),
    }

    return {
        "test_type": "httpx_load_test",
        "method": method,
        "url": url,
        "metrics": metrics,
        "errors": error_samples if error_samples else None,
    }


def print_report(report: dict) -> None:
    """打印压测报告到控制台"""
    metrics = report.get("metrics", {})
    print(f"\n{'='*60}")
    print(f"  压测结果: {report.get('method', 'N/A')} {report.get('url', 'N/A')}")
    print(f"{'='*60}")
    print(f"  总请求数:     {metrics.get('total_requests', 0)}")
    print(f"  成功请求:     {metrics.get('success_requests', 0)}")
    print(f"  失败请求:     {metrics.get('failed_requests', 0)}")
    print(f"  错误率:       {metrics.get('error_rate', 0):.2%}")
    print(f"{'─'*60}")
    print(f"  平均延迟:     {metrics.get('avg_latency_ms', 0):.2f} ms")
    print(f"  最小延迟:     {metrics.get('min_latency_ms', 0):.2f} ms")
    print(f"  最大延迟:     {metrics.get('max_latency_ms', 0):.2f} ms")
    print(f"  P50 延迟:     {metrics.get('p50_latency_ms', 0):.2f} ms")
    print(f"  P90 延迟:     {metrics.get('p90_latency_ms', 0):.2f} ms")
    print(f"  P95 延迟:     {metrics.get('p95_latency_ms', 0):.2f} ms")
    print(f"  P99 延迟:     {metrics.get('p99_latency_ms', 0):.2f} ms")
    print(f"  QPS:          {metrics.get('qps', 0):.2f}")
    print(f"{'─'*60}")

    errors = report.get("errors")
    if errors:
        print(f"  错误样例:")
        for e in errors:
            print(f"    - HTTP {e.get('status_code', 'N/A')} | {e.get('exception', 'Unknown')} | 出现 {e.get('count', 0)} 次")
            print(f"      详情: {e.get('sample_error', '')}")
    print(f"{'='*60}\n")


def save_report(report: dict, output_dir: str, endpoint_name: str) -> str:
    """保存 JSON 报告到文件"""
    report_dir = Path(output_dir)
    report_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"httpx_{endpoint_name}_{timestamp}.json"
    filepath = report_dir / filename

    report["timestamp"] = datetime.now().isoformat()

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return str(filepath)


def main():
    parser = argparse.ArgumentParser(description="Sage 后端 HTTP 接口压测")
    parser.add_argument("--config", default="performance/config.yaml", help="配置文件路径")
    parser.add_argument("--endpoint", default="health", help="测试端点名称")
    parser.add_argument("--concurrency", type=int, default=None, help="并发数")
    parser.add_argument("--total-requests", type=int, default=None, help="总请求数")
    parser.add_argument("--duration-seconds", type=int, default=None, help="持续时间（秒）")
    parser.add_argument("--timeout-seconds", type=int, default=None, help="请求超时（秒）")
    args = parser.parse_args()

    # 加载配置
    config = load_config(args.config)
    endpoint_config = get_endpoint_config(config, args.endpoint)
    headers = build_headers(config)

    base_url = config.get("base_url", "http://127.0.0.1:8888")
    load_config_section = config.get("load", {})
    report_config = config.get("report", {})

    # 命令行参数覆盖
    concurrency = args.concurrency or load_config_section.get("concurrency", 10)
    total_requests = args.total_requests or load_config_section.get("total_requests", 100)
    duration_seconds = args.duration_seconds if args.duration_seconds is not None else load_config_section.get("duration_seconds")
    timeout_seconds = args.timeout_seconds or load_config_section.get("timeout_seconds", 60)

    # 执行压测
    report = asyncio.run(
        run_load_test(
            base_url=base_url,
            endpoint_config=endpoint_config,
            headers=headers,
            concurrency=concurrency,
            total_requests=total_requests,
            duration_seconds=duration_seconds,
            timeout_seconds=timeout_seconds,
        )
    )

    # 打印报告
    print_report(report)

    # 保存报告（output_dir 相对于配置文件目录解析）
    output_dir = report_config.get("output_dir", "reports")
    config_dir = Path(args.config).parent.resolve()
    if not Path(output_dir).is_absolute():
        output_dir = str(config_dir / output_dir)
    filepath = save_report(report, output_dir, args.endpoint)
    print(f"报告已保存: {filepath}")


if __name__ == "__main__":
    main()
