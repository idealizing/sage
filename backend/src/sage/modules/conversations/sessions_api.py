from fastapi import APIRouter, HTTPException, Depends
from sage.core.database import pool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sage.modules.auth import get_current_user
import json

router = APIRouter()


def _namespaced(user_id: str, session_id: str) -> str:
    """给 thread_id 加 user_id 前缀实现隔离"""
    return f"{user_id}:{session_id}"


def _strip_prefix(user_id: str, thread_id: str) -> str:
    """去掉 user_id: 前缀，返回原始 session_id"""
    prefix = f"{user_id}:"
    if thread_id.startswith(prefix):
        return thread_id[len(prefix):]
    return thread_id


@router.get("/sessions")
async def list_sessions(current_user: dict = Depends(get_current_user)):
    """获取当前用户的会话列表（按 user_id 隔离）"""
    user_id = current_user["id"]
    prefix = f"{user_id}:%"

    async with pool.connection() as conn:
        result = await conn.execute("""
            SELECT
                thread_id,
                COUNT(*) as checkpoint_count,
                MAX((checkpoint->>'ts')::text) as latest_time
            FROM checkpoints
            WHERE thread_id LIKE %s
            GROUP BY thread_id
            ORDER BY latest_time DESC
        """, (prefix,))

        rows = await result.fetchall()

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
                        'id': _strip_prefix(user_id, thread_id),
                        'title': title,
                        'message_count': len(messages),
                        'latest_time': latest_time
                    })
            except Exception as e:
                print(f"Error loading session {thread_id}: {e}")
                sessions.append({
                    'id': _strip_prefix(user_id, thread_id),
                    'title': f'会话 {thread_id[:8]}',
                    'message_count': checkpoint_count,
                    'latest_time': latest_time
                })

        return {"sessions": sessions}


@router.delete("/sessions/{thread_id}")
async def delete_session(thread_id: str, current_user: dict = Depends(get_current_user)):
    """删除指定会话（仅限当前用户）"""
    user_id = current_user["id"]
    namespaced_id = _namespaced(user_id, thread_id)

    async with pool.connection() as conn:
        result = await conn.execute(
            "SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s",
            (namespaced_id,)
        )
        row = await result.fetchone()
        if row[0] == 0:
            raise HTTPException(status_code=404, detail="会话不存在")

        await conn.execute(
            "DELETE FROM checkpoint_blobs WHERE thread_id = %s",
            (namespaced_id,)
        )
        await conn.execute(
            "DELETE FROM checkpoint_writes WHERE thread_id = %s",
            (namespaced_id,)
        )
        await conn.execute(
            "DELETE FROM checkpoints WHERE thread_id = %s",
            (namespaced_id,)
        )

    return {"detail": "会话已删除"}


@router.get("/sessions/{thread_id}/messages")
async def get_session_messages(thread_id: str, current_user: dict = Depends(get_current_user)):
    """获取指定会话的消息历史（仅限当前用户）"""
    user_id = current_user["id"]
    namespaced_id = _namespaced(user_id, thread_id)

    checkpointer = AsyncPostgresSaver(pool)
    config = {"configurable": {"thread_id": namespaced_id}}

    try:
        state = await checkpointer.aget_tuple(config)
        if not state or not state.checkpoint:
            return {"messages": []}

        channel_values = state.checkpoint.get('channel_values', {})
        messages = channel_values.get('messages', [])

        formatted_messages = []
        for i, msg in enumerate(messages):
            msg_type = getattr(msg, 'type', 'unknown')
            content = getattr(msg, 'content', '')

            if msg_type == 'human':
                role = 'user'
            elif msg_type == 'ai':
                role = 'assistant'
            else:
                role = msg_type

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
