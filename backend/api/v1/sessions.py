from fastapi import APIRouter, HTTPException
from db.connection import pool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
import json

router = APIRouter()


@router.get("/sessions")
async def list_sessions():
    """获取所有会话列表"""
    async with pool.connection() as conn:
        # 查询每个 thread_id 的最新时间戳
        result = await conn.execute("""
            SELECT
                thread_id,
                COUNT(*) as checkpoint_count,
                MAX((checkpoint->>'ts')::text) as latest_time
            FROM checkpoints
            WHERE thread_id IS NOT NULL AND thread_id != ''
            GROUP BY thread_id
            ORDER BY latest_time DESC
        """)

        rows = await result.fetchall()

        # 使用 checkpointer 获取每个会话的详细信息
        checkpointer = AsyncPostgresSaver(pool)

        sessions = []
        for row in rows:
            thread_id = row[0]
            checkpoint_count = row[1]
            latest_time = row[2]

            config = {"configurable": {"thread_id": thread_id}}
            try:
                state = await checkpointer.aget_tuple(config)
                if state and state.checkpoint:
                    channel_values = state.checkpoint.get('channel_values', {})
                    messages = channel_values.get('messages', [])

                    # 找第一条用户消息作为标题
                    title = f'会话 {thread_id[:8]}'
                    for msg in messages:
                        if hasattr(msg, 'type') and msg.type == 'human':
                            content = getattr(msg, 'content', '')
                            if isinstance(content, str):
                                title = content[:25] + ('...' if len(content) > 25 else '')
                            elif isinstance(content, list):
                                text_parts = []
                                for part in content:
                                    if isinstance(part, str):
                                        text_parts.append(part)
                                    elif hasattr(part, 'text'):
                                        text_parts.append(part.text)
                                full_text = '\n'.join(text_parts)
                                title = full_text[:25] + ('...' if len(full_text) > 25 else '')
                            break

                    sessions.append({
                        'id': thread_id,
                        'title': title,
                        'message_count': len(messages),
                        'latest_time': latest_time
                    })
            except Exception as e:
                print(f"Error loading session {thread_id}: {e}")
                sessions.append({
                    'id': thread_id,
                    'title': f'会话 {thread_id[:8]}',
                    'message_count': checkpoint_count,
                    'latest_time': latest_time
                })

        # 已按时间排序（SQL ORDER BY）
        return {"sessions": sessions}


@router.delete("/sessions/{thread_id}")
async def delete_session(thread_id: str):
    """删除指定会话及其所有数据"""
    async with pool.connection() as conn:
        # 检查会话是否存在
        result = await conn.execute(
            "SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s",
            (thread_id,)
        )
        row = await result.fetchone()
        if row[0] == 0:
            raise HTTPException(status_code=404, detail="会话不存在")

        # 删除 checkpoint_blobs
        await conn.execute(
            "DELETE FROM checkpoint_blobs WHERE thread_id = %s",
            (thread_id,)
        )
        # 删除 checkpoint_writes
        await conn.execute(
            "DELETE FROM checkpoint_writes WHERE thread_id = %s",
            (thread_id,)
        )
        # 删除 checkpoints
        await conn.execute(
            "DELETE FROM checkpoints WHERE thread_id = %s",
            (thread_id,)
        )

    return {"detail": "会话已删除"}


@router.get("/sessions/{thread_id}/messages")
async def get_session_messages(thread_id: str):
    """获取指定会话的消息历史"""
    checkpointer = AsyncPostgresSaver(pool)
    config = {"configurable": {"thread_id": thread_id}}

    try:
        state = await checkpointer.aget_tuple(config)
        if not state or not state.checkpoint:
            return {"messages": []}

        channel_values = state.checkpoint.get('channel_values', {})
        messages = channel_values.get('messages', [])

        # 转换消息格式
        formatted_messages = []
        for i, msg in enumerate(messages):
            msg_type = getattr(msg, 'type', 'unknown')
            content = getattr(msg, 'content', '')

            # 处理不同消息类型
            if msg_type == 'human':
                role = 'user'
            elif msg_type == 'ai':
                role = 'assistant'
            else:
                role = msg_type

            # 处理内容（可能是列表）
            if isinstance(content, list):
                text_parts = []
                for part in content:
                    if isinstance(part, str):
                        text_parts.append(part)
                    elif hasattr(part, 'text'):
                        text_parts.append(part.text)
                content = '\n'.join(text_parts)

            formatted_messages.append({
                'id': str(i),
                'role': role,
                'content': content,
                'time': None
            })

        return {"messages": formatted_messages}
    except Exception as e:
        print(f"Error loading messages for {thread_id}: {e}")
        return {"messages": []}