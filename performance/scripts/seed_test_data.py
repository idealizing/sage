"""
Sage 后端测试数据生成脚本

生成测试 session 和 messages 数据，直接写入 PostgreSQL。
数据带 perf_test_ 前缀标记，支持 --cleanup 安全清理。

注意: 此脚本直接操作数据库，请确保数据库连接参数正确。
建议先在测试环境验证后再用于生产环境。

用法:
    python performance/scripts/seed_test_data.py --sessions 5 --messages-per-session 10
    python performance/scripts/seed_test_data.py --cleanup
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

# 尝试加载 dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import psycopg
import yaml


TEST_PREFIX = "perf_test_"


def load_config(config_path: str) -> dict:
    """加载 YAML 配置"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_database_url(config: dict) -> str:
    """获取数据库连接 URL"""
    db_config = config.get("database", {})

    # 如果直接配置了 database_url
    if db_config.get("database_url"):
        return db_config["database_url"]

    # 从环境变量读取
    host = os.environ.get(db_config.get("host_env", "POSTGRES_HOST"), "127.0.0.1")
    port = os.environ.get(db_config.get("port_env", "POSTGRES_PORT"), "5432")
    user = os.environ.get(db_config.get("user_env", "POSTGRES_USER"), "postgres")
    password = os.environ.get(db_config.get("password_env", "POSTGRES_PASSWORD"), "")
    db = os.environ.get(db_config.get("db_env", "POSTGRES_DB"), "chat_agent_db")

    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


async def check_connection(dsn: str) -> bool:
    """检查数据库连接"""
    try:
        conn = await psycopg.AsyncConnection.connect(dsn)
        await conn.close()
        return True
    except Exception as e:
        print(f"数据库连接失败: {e}")
        return False


async def generate_test_data(
    dsn: str,
    sessions: int,
    messages_per_session: int,
    tool_logs: int = 0,
) -> dict:
    """生成测试数据"""
    print(f"\n{'='*60}")
    print(f"  生成测试数据")
    print(f"  Sessions: {sessions}  Messages/Session: {messages_per_session}")
    print(f"{'='*60}\n")

    conn = await psycopg.AsyncConnection.connect(dsn)
    stats = {
        "sessions_created": 0,
        "checkpoints_created": 0,
        "messages_created": 0,
        "errors": [],
    }

    try:
        async with conn.cursor() as cur:
            for i in range(sessions):
                session_id = f"{TEST_PREFIX}session_{uuid.uuid4().hex[:12]}_{i}"
                thread_ts = datetime.now().isoformat()

                # 模拟 checkpoint 数据
                # LangGraph checkpoint 结构
                checkpoint_id = f"cp_{uuid.uuid4().hex}"
                checkpoint_data = {
                    "channel_values": {
                        "messages": []
                    },
                    "channel_versions": {},
                    "versions_seen": {},
                    "ts": thread_ts,
                }

                # 生成消息
                messages = []
                for j in range(messages_per_session):
                    msg_id = uuid.uuid4().hex[:8]
                    role = "user" if j % 2 == 0 else "assistant"
                    content = f"测试消息 #{j+1} - {session_id} - {role}"

                    msg_data = {
                        "type": role if role == "user" else "ai",
                        "content": content,
                    }

                    if role == "user":
                        msg_data = {
                            "type": "human",
                            "content": content,
                        }
                    else:
                        msg_data = {
                            "type": "ai",
                            "content": content,
                        }

                    messages.append(msg_data)

                # 更新 checkpoint 的 messages
                checkpoint_data["channel_values"]["messages"] = messages

                # 插入 checkpoint
                try:
                    await cur.execute("""
                        INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (
                        session_id,
                        "",
                        checkpoint_id,
                        None,
                        "checkpoint",
                        json.dumps(checkpoint_data),
                        json.dumps({"performance_test": True, "created_at": thread_ts})
                    ))
                    stats["checkpoints_created"] += 1
                    stats["messages_created"] += len(messages)
                    stats["sessions_created"] += 1
                    print(f"  创建 Session: {session_id} ({messages_per_session} messages)")
                except Exception as e:
                    stats["errors"].append(f"Session {session_id}: {str(e)[:100]}")
                    print(f"  ❌ Session {session_id} 失败: {e}")

        await conn.commit()
        print(f"\n{'─'*60}")
        print(f"  完成:")
        print(f"    Sessions: {stats['sessions_created']}")
        print(f"    Checkpoints: {stats['checkpoints_created']}")
        print(f"    Messages: {stats['messages_created']}")
        if stats["errors"]:
            print(f"    错误: {len(stats['errors'])}")
        print(f"{'─'*60}\n")

    except Exception as e:
        print(f"数据库操作失败: {e}")
        stats["errors"].append(str(e)[:200])
    finally:
        await conn.close()

    return stats


async def cleanup_test_data(dsn: str) -> dict:
    """清理测试数据"""
    print(f"\n{'='*60}")
    print(f"  清理测试数据 (前缀: {TEST_PREFIX})")
    print(f"{'='*60}\n")

    conn = await psycopg.AsyncConnection.connect(dsn)
    stats = {
        "checkpoints_deleted": 0,
        "blobs_deleted": 0,
        "writes_deleted": 0,
        "errors": [],
    }

    try:
        async with conn.cursor() as cur:
            # 删除 checkpoint_blobs
            await cur.execute(f"""
                DELETE FROM checkpoint_blobs WHERE thread_id LIKE '{TEST_PREFIX}%'
            """)
            stats["blobs_deleted"] = cur.rowcount or 0
            print(f"  删除 checkpoint_blobs: {stats['blobs_deleted']}")

            # 删除 checkpoint_writes
            await cur.execute(f"""
                DELETE FROM checkpoint_writes WHERE thread_id LIKE '{TEST_PREFIX}%'
            """)
            stats["writes_deleted"] = cur.rowcount or 0
            print(f"  删除 checkpoint_writes: {stats['writes_deleted']}")

            # 删除 checkpoints
            await cur.execute(f"""
                DELETE FROM checkpoints WHERE thread_id LIKE '{TEST_PREFIX}%'
            """)
            stats["checkpoints_deleted"] = cur.rowcount or 0
            print(f"  删除 checkpoints: {stats['checkpoints_deleted']}")

            # 可选：删除 store 中的测试记忆
            try:
                await cur.execute(f"""
                    DELETE FROM store WHERE key LIKE '{TEST_PREFIX}%'
                """)
                store_deleted = cur.rowcount or 0
                print(f"  删除 store: {store_deleted}")
            except Exception:
                pass  # store 表可能不存在或结构不同

        await conn.commit()
        print(f"\n{'─'*60}")
        print(f"  清理完成:")
        print(f"    Checkpoints: {stats['checkpoints_deleted']}")
        print(f"    Blobs: {stats['blobs_deleted']}")
        print(f"    Writes: {stats['writes_deleted']}")
        print(f"{'─'*60}\n")

    except Exception as e:
        print(f"清理失败: {e}")
        stats["errors"].append(str(e)[:200])
    finally:
        await conn.close()

    return stats


async def list_test_data(dsn: str) -> list[str]:
    """列出当前测试数据"""
    conn = await psycopg.AsyncConnection.connect(dsn)
    sessions = []

    try:
        async with conn.cursor() as cur:
            await cur.execute(f"""
                SELECT thread_id, COUNT(*) FROM checkpoints
                WHERE thread_id LIKE '{TEST_PREFIX}%'
                GROUP BY thread_id
            """)
            rows = await cur.fetchall()
            sessions = [row[0] for row in rows]
    finally:
        await conn.close()

    return sessions


def main():
    parser = argparse.ArgumentParser(description="Sage 测试数据生成脚本")
    parser.add_argument("--config", default="performance/config.yaml", help="配置文件路径")
    parser.add_argument("--sessions", type=int, default=5, help="生成 Session 数量")
    parser.add_argument("--messages-per-session", type=int, default=10, help="每 Session 消息数")
    parser.add_argument("--tool-logs", type=int, default=0, help="工具调用日志数")
    parser.add_argument("--cleanup", action="store_true", help="清理测试数据")
    parser.add_argument("--list", action="store_true", help="列出测试数据")
    args = parser.parse_args()

    # 加载配置
    config = load_config(args.config)
    dsn = get_database_url(config)

    # 检查连接
    print(f"数据库连接: {dsn.split('@')[1] if '@' in dsn else dsn}")
    if not asyncio.run(check_connection(dsn)):
        print("❌ 无法连接数据库，请检查配置")
        sys.exit(1)

    print("✅ 数据库连接成功")

    if args.list:
        sessions = asyncio.run(list_test_data(dsn))
        print(f"\n当前测试数据 (前缀: {TEST_PREFIX}):")
        for s in sessions:
            print(f"  - {s}")
        print(f"总数: {len(sessions)}")
        return

    if args.cleanup:
        asyncio.run(cleanup_test_data(dsn))
    else:
        asyncio.run(generate_test_data(
            dsn=dsn,
            sessions=args.sessions,
            messages_per_session=args.messages_per_session,
            tool_logs=args.tool_logs,
        ))


if __name__ == "__main__":
    main()