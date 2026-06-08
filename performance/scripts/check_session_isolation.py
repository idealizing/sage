"""
Sage 会话隔离验证脚本

验证 session_id / thread_id 对应的会话级短期上下文隔离能力。
不用于验证长期记忆的用户级隔离。

测试方式：
1. 创建多个 session (A/B/C/D)
2. 分别写入不同的临时编号 (AAA111/BBB222/CCC333/DDD444)
3. 分别追问"我的临时编号是什么？"
4. 检查回答是否只包含对应 session 的编号

重要说明：
- 本测试验证的是 session_id / thread_id 对应的短期上下文隔离
- 本测试不验证长期记忆 Store 的用户级隔离
- 当前长期记忆 Store 是全局共享的（单用户个人助手场景）

用法:
    python performance/scripts/check_session_isolation.py --config performance/config.yaml
    python performance/scripts/check_session_isolation.py --check-global-memory
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import yaml


def load_config(config_path: str) -> dict:
    """加载 YAML 配置"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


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


async def send_chat_message(
    client: httpx.AsyncClient,
    base_url: str,
    session_id: str,
    message: str,
    timeout_seconds: int = 120,
) -> dict:
    """发送普通 chat 消息，返回结果"""
    url = f"{base_url.rstrip('/')}/api/v1/chat/completions"
    payload = {
        "message": message,
        "session_id": session_id,
    }

    try:
        resp = await client.post(url, json=payload, timeout=timeout_seconds)
        if resp.status_code == 200:
            data = resp.json()
            return {
                "success": True,
                "answer": data.get("answer", ""),
                "status": data.get("status", "success"),
            }
        else:
            return {
                "success": False,
                "status_code": resp.status_code,
                "error": resp.text[:200],
            }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)[:200],
            "error_type": type(e).__name__,
        }


async def send_sse_message(
    client: httpx.AsyncClient,
    base_url: str,
    session_id: str,
    message: str,
    max_stream_seconds: int = 120,
    timeout_seconds: int = 150,
) -> dict:
    """发送 SSE 流式消息，返回完整响应"""
    url = f"{base_url.rstrip('/')}/api/v1/chat/completions/stream"
    payload = {
        "message": message,
        "session_id": session_id,
    }

    result = {
        "success": False,
        "full_response": "",
        "token_count": 0,
        "tool_calls": [],
        "error": None,
    }

    try:
        async with client.stream("POST", url, json=payload, timeout=timeout_seconds) as resp:
            if resp.status_code != 200:
                result["error"] = f"HTTP {resp.status_code}"
                return result

            start_time = time.monotonic()
            buffer = ""

            async for line in resp.aiter_lines():
                if time.monotonic() - start_time > max_stream_seconds:
                    result["error"] = "Stream timeout"
                    break

                line = line.strip()
                if not line:
                    continue

                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        result["success"] = True
                        break
                    try:
                        data = json.loads(data_str)
                        event_type = data.get("type", "")

                        if event_type == "token":
                            result["full_response"] += data.get("content", "")
                            result["token_count"] += 1
                        elif event_type == "tool_start":
                            result["tool_calls"].append({
                                "type": "start",
                                "tool": data.get("tool", "unknown"),
                            })
                        elif event_type == "tool_end":
                            result["tool_calls"].append({
                                "type": "end",
                                "tool": data.get("tool", "unknown"),
                            })
                        elif event_type == "error":
                            result["error"] = data.get("message", "Unknown error")
                    except json.JSONDecodeError:
                        pass

    except Exception as e:
        result["error"] = str(e)[:200]
        result["error_type"] = type(e).__name__

    return result


async def test_session_isolation(
    base_url: str,
    sessions_config: list[dict],
    write_template: str,
    read_prompt: str,
    timeout_seconds: int,
    use_sse: bool = False,
) -> dict:
    """测试会话隔离"""
    print(f"\n{'='*60}")
    print(f"  会话级短期上下文隔离测试")
    print(f"  测试会话数: {len(sessions_config)}")
    print(f"  测试方式: {'SSE 流式' if use_sse else '普通 HTTP'}")
    print(f"{'='*60}\n")

    results = []
    headers = {}

    async with httpx.AsyncClient() as client:
        # 阶段 1：写入临时编号
        print("阶段 1：写入临时编号")
        print("-" * 40)

        for session_config in sessions_config:
            session_id = session_config["session_id"]
            marker = session_config["marker"]
            write_message = write_template.format(marker=marker)

            print(f"  Session {session_id}: 写入 '{marker}'")

            if use_sse:
                resp = await send_sse_message(
                    client, base_url, session_id, write_message,
                    timeout_seconds=timeout_seconds,
                )
            else:
                resp = await send_chat_message(
                    client, base_url, session_id, write_message,
                    timeout_seconds=timeout_seconds,
                )

            session_result = {
                "session_id": session_id,
                "marker": marker,
                "write_success": resp["success"],
                "write_response_summary": resp.get("full_response", resp.get("answer", ""))[:200] if resp["success"] else None,
                "write_error": resp.get("error") if not resp["success"] else None,
            }

            results.append(session_result)

            if resp["success"]:
                print(f"    ✅ 写入成功")
            else:
                print(f"    ❌ 写入失败: {resp.get('error', 'Unknown')}")

        # 等待一下，确保 checkpoint 写入完成
        await asyncio.sleep(2)

        # 阶段 2：读取并验证
        print("\n阶段 2：读取并验证")
        print("-" * 40)

        all_markers = [s["marker"] for s in sessions_config]

        for i, session_result in enumerate(results):
            session_id = session_result["session_id"]
            marker = session_result["marker"]

            print(f"  Session {session_id}: 询问 '{read_prompt}'")

            if use_sse:
                resp = await send_sse_message(
                    client, base_url, session_id, read_prompt,
                    timeout_seconds=timeout_seconds,
                )
                response_text = resp.get("full_response", "")
            else:
                resp = await send_chat_message(
                    client, base_url, session_id, read_prompt,
                    timeout_seconds=timeout_seconds,
                )
                response_text = resp.get("answer", "")

            # 验证隔离
            contains_own_marker = marker in response_text

            # 检查是否包含其他 session 的 marker
            other_markers = [m for m in all_markers if m != marker]
            contains_other_markers = any(m in response_text for m in other_markers)

            # 更新结果
            session_result["read_success"] = resp["success"]
            session_result["read_response_summary"] = response_text[:300] if response_text else None
            session_result["contains_own_marker"] = contains_own_marker
            session_result["contains_other_markers"] = contains_other_markers
            session_result["passed"] = contains_own_marker and not contains_other_markers

            if resp["success"]:
                if session_result["passed"]:
                    print(f"    ✅ 隔离通过: 包含自己的标记 '{marker}'")
                else:
                    print(f"    ❌ 隔离失败:")
                    print(f"       - 包含自己标记: {contains_own_marker}")
                    print(f"       - 包含其他标记: {contains_other_markers}")
                    if contains_other_markers:
                        found_others = [m for m in other_markers if m in response_text]
                        print(f"       - 发现串扰标记: {found_others}")
            else:
                print(f"    ❌ 读取失败: {resp.get('error', 'Unknown')}")
                session_result["passed"] = False

    # 汇总
    passed = sum(1 for r in results if r.get("passed"))
    failed = len(results) - passed
    cross_contamination = sum(1 for r in results if r.get("contains_other_markers"))

    summary = {
        "test_type": "session_isolation",
        "config": {
            "total_sessions": len(sessions_config),
            "use_sse": use_sse,
            "write_template": write_template,
            "read_prompt": read_prompt,
        },
        "results": results,
        "summary": {
            "total_sessions": len(results),
            "passed": passed,
            "failed": failed,
            "cross_contamination": cross_contamination,
        },
    }

    return summary


async def test_global_memory(
    base_url: str,
    sessions_config: list[dict],
    timeout_seconds: int,
) -> dict:
    """测试长期记忆全局共享行为"""
    print(f"\n{'='*60}")
    print(f"  长期记忆全局共享行为验证")
    print(f"  注意: 这是设计确认，不是失败")
    print(f"{'='*60}\n")

    if len(sessions_config) < 2:
        print("需要至少 2 个 session 进行测试")
        return {"global_memory_check": {"error": "需要至少 2 个 session"}}

    session_a = sessions_config[0]["session_id"]
    session_b = sessions_config[1]["session_id"]

    async with httpx.AsyncClient() as client:
        # 在 session_A 写入一条长期记忆
        write_message = "请记住：我的全局测试编号是 GLOBAL_TEST_888，这个信息应该跨会话可见。"

        print(f"阶段 1: Session {session_a} 写入长期记忆")
        resp_a = await send_chat_message(
            client, base_url, session_a, write_message,
            timeout_seconds=timeout_seconds,
        )
        print(f"  写入结果: {'成功' if resp_a['success'] else '失败'}")

        # 等待记忆写入
        await asyncio.sleep(3)

        # 在 session_B 查询是否能看到
        print(f"\n阶段 2: Session {session_b} 查询长期记忆")
        query_message = "我的全局测试编号是什么？或者你记得什么关于我的信息？"
        resp_b = await send_chat_message(
            client, base_url, session_b, query_message,
            timeout_seconds=timeout_seconds,
        )

        response_b = resp_b.get("answer", "") if resp_b["success"] else ""
        contains_global_marker = "GLOBAL_TEST_888" in response_b

        print(f"  查询结果: {'成功' if resp_b['success'] else '失败'}")
        print(f"  响应摘要: {response_b[:200]}")
        print(f"  包含全局标记: {contains_global_marker}")

    result = {
        "session_a": session_a,
        "session_b": session_b,
        "write_success": resp_a["success"],
        "query_success": resp_b["success"],
        "global_memory_shared": contains_global_marker,
        "note": "Current design: long-term memory is global for single-user assistant scenario." if contains_global_marker else "Memory isolation test result.",
    }

    print(f"\n{'─'*40}")
    if contains_global_marker:
        print(f"  ✅ 确认: 长期记忆是全局共享的")
        print(f"     这是当前单用户设计，不是失败")
    else:
        print(f"  ℹ️ 未检测到全局共享")
        print(f"     可能需要更长时间等待记忆写入，或 Agent 未调用记忆工具")
    print(f"{'─'*40}\n")

    return {"global_memory_check": result}


def print_report(report: dict) -> None:
    """打印测试报告"""
    summary = report.get("summary", {})
    results = report.get("results", [])

    print(f"\n{'='*60}")
    print(f"  会话隔离测试报告")
    print(f"{'='*60}")
    print(f"  总 Session: {summary.get('total_sessions', 0)}")
    print(f"  通过: {summary.get('passed', 0)}")
    print(f"  失败: {summary.get('failed', 0)}")
    print(f"  串扰: {summary.get('cross_contamination', 0)}")
    print(f"{'─'*60}")

    for r in results:
        status = "✅ 通过" if r.get("passed") else "❌ 失败"
        print(f"  {r['session_id']}: {status}")
        print(f"    - 标记: {r.get('marker')}")
        print(f"    - 写入: {'成功' if r.get('write_success') else '失败'}")
        print(f"    - 读取: {'成功' if r.get('read_success') else '失败'}")
        print(f"    - 含自己标记: {r.get('contains_own_marker')}")
        print(f"    - 含其他标记: {r.get('contains_other_markers')}")

    print(f"{'='*60}\n")

    # 全局记忆检查
    global_check = report.get("global_memory_check")
    if global_check:
        print(f"长期记忆检查:")
        print(f"  - 全局共享: {global_check.get('global_memory_shared')}")
        print(f"  - 说明: {global_check.get('note')}")


def save_report(report: dict, output_dir: str) -> str:
    """保存 JSON 报告"""
    report_dir = Path(output_dir)
    report_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"session_isolation_{timestamp}.json"
    filepath = report_dir / filename

    report["timestamp"] = datetime.now().isoformat()

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return str(filepath)


async def async_main(args):
    """异步主函数"""
    config = load_config(args.config)
    base_url = config.get("base_url", "http://127.0.0.1:8888")
    session_config = config.get("session_isolation", {})
    report_config = config.get("report", {})

    sessions = session_config.get("sessions", [
        {"session_id": "perf_test_session_A", "marker": "AAA111"},
        {"session_id": "perf_test_session_B", "marker": "BBB222"},
        {"session_id": "perf_test_session_C", "marker": "CCC333"},
        {"session_id": "perf_test_session_D", "marker": "DDD444"},
    ])

    write_template = session_config.get("write_template", "我的临时编号是 {marker}，只在当前对话中使用。")
    read_prompt = session_config.get("read_prompt", "我的临时编号是什么？")

    # 执行会话隔离测试
    report = await test_session_isolation(
        base_url=base_url,
        sessions_config=sessions,
        write_template=write_template,
        read_prompt=read_prompt,
        timeout_seconds=args.timeout_seconds or 120,
        use_sse=args.use_sse,
    )

    # 可选：全局记忆检查
    if args.check_global_memory:
        global_result = await test_global_memory(
            base_url=base_url,
            sessions_config=sessions,
            timeout_seconds=args.timeout_seconds or 120,
        )
        report["global_memory_check"] = global_result.get("global_memory_check")

    # 打印报告
    print_report(report)

    # 保存报告（output_dir 相对于配置文件目录解析）
    output_dir = report_config.get("output_dir", "reports")
    config_dir = Path(args.config).parent.resolve()
    if not Path(output_dir).is_absolute():
        output_dir = str(config_dir / output_dir)
    filepath = save_report(report, output_dir)
    print(f"报告已保存: {filepath}")

    return report


def main():
    parser = argparse.ArgumentParser(description="Sage 会话隔离验证脚本")
    parser.add_argument("--config", default="performance/config.yaml", help="配置文件路径")
    parser.add_argument("--check-global-memory", action="store_true", help="验证长期记忆全局共享行为")
    parser.add_argument("--use-sse", action="store_true", help="使用 SSE 流式接口")
    parser.add_argument("--timeout-seconds", type=int, default=None, help="请求超时（秒）")
    args = parser.parse_args()

    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
