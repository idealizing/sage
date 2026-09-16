import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, Request, Response

from sage.modules.conversations.chat_service import ChatService
from sage.modules.auth.api import refresh_token


class Agent:
    def __init__(self, events):
        self.events = events

    async def astream_events(self, *args, **kwargs):
        for event in self.events:
            if isinstance(event, BaseException):
                raise event
            yield event


def token(text):
    return {"event": "on_chat_model_stream", "data": {"chunk": SimpleNamespace(content=text)}}


@pytest.fixture
def runtime():
    store = SimpleNamespace(
        load_recent=AsyncMock(return_value=[]), save_user_message=AsyncMock(),
        save_assistant_message=AsyncMock(),
    )
    with (
        patch('sage.modules.conversations.chat_service.message_store', store),
        patch('sage.modules.conversations.chat_service.init_compiled_agent') as factory,
        patch('sage.modules.conversations.chat_service.mcp_manager') as mcp,
    ):
        mcp.get_all_tools.return_value = []
        mcp.get_mcp_names.return_value = []
        yield store, factory


def stream(disconnect=None):
    return ChatService().stream(user_id='owner', session_id='session', message='hello',
                                images=None, is_disconnected=disconnect or AsyncMock(return_value=False))


@pytest.mark.asyncio
async def test_success_persists_once_and_finishes(runtime):
    store, factory = runtime
    factory.return_value = Agent([token('你好'), token('世界')])
    events = [event async for event in stream()]
    assert events[-1] == {'type': 'done'}
    store.save_assistant_message.assert_awaited_once()
    assert store.save_assistant_message.await_args.kwargs['content'] == '你好世界'
    assert store.save_assistant_message.await_args.kwargs['user_id'] == 'owner'


@pytest.mark.asyncio
async def test_disconnect_keeps_only_delivered_text(runtime):
    store, factory = runtime
    factory.return_value = Agent([token('已收到'), token('未收到')])
    events = [event async for event in stream(AsyncMock(side_effect=[False, True]))]
    assert events == [{'type': 'token', 'content': '已收到'}]
    assert store.save_assistant_message.await_args.kwargs['content'] == '已收到'


@pytest.mark.asyncio
async def test_cancellation_preserves_partial_reply_and_propagates(runtime):
    store, factory = runtime
    factory.return_value = Agent([token('partial'), asyncio.CancelledError()])
    with pytest.raises(asyncio.CancelledError):
        _ = [event async for event in stream()]
    assert store.save_assistant_message.await_args.kwargs['content'] == 'partial'


@pytest.mark.asyncio
async def test_model_failure_does_not_expose_provider_details(runtime):
    store, factory = runtime
    factory.return_value = Agent([token('partial'), RuntimeError('private-provider-details')])
    events = [event async for event in stream()]
    assert events[-1]['type'] == 'error'
    assert 'private-provider' not in str(events)
    assert store.save_assistant_message.await_args.kwargs['content'] == 'partial'
    assert not any(event['type'] == 'done' for event in events)


@pytest.mark.asyncio
async def test_history_failure_is_a_visible_error(runtime):
    store, _ = runtime
    store.load_recent.side_effect = RuntimeError('database detail')
    events = [event async for event in stream()]
    assert events == [{'type': 'error', 'message': '消息加载或保存失败'}]
    store.save_user_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_save_failure_does_not_report_success(runtime):
    store, factory = runtime
    factory.return_value = Agent([token('answer')])
    store.save_assistant_message.side_effect = RuntimeError('database detail')
    events = [event async for event in stream()]
    assert events[-1]['type'] == 'error'
    assert not any(event['type'] == 'done' for event in events)


@pytest.mark.asyncio
async def test_parallel_tool_completion_tracks_correct_call(runtime):
    store, factory = runtime
    factory.return_value = Agent([
        {'event': 'on_tool_start', 'name': 'first', 'run_id': 'a'},
        {'event': 'on_tool_start', 'name': 'second', 'run_id': 'b'},
        {'event': 'on_tool_end', 'name': 'first', 'run_id': 'a'},
        RuntimeError('interrupted'),
    ])
    _ = [event async for event in stream()]
    assert store.save_assistant_message.await_args.kwargs['tool_calls'] == [
        {'tool': 'first', 'status': 'complete'}, {'tool': 'second', 'status': 'interrupted'}]


@pytest.mark.asyncio
async def test_image_links_survive_follow_up_turns(runtime):
    store, _ = runtime
    store.load_recent.return_value = [{'role': 'user', 'content': 'look', 'tool_calls': {'images': ['https://example.com/image.png']}}]
    messages = await ChatService()._messages(user_id='owner', session_id='session', current_message='follow up', images=None)
    assert 'https://example.com/image.png' in messages[0].content
    assert messages[-1].content == 'follow up'


@pytest.mark.asyncio
async def test_disabled_account_cannot_refresh_tokens():
    request = Request({'type': 'http', 'headers': [(b'cookie', b'refresh_token=test')]})
    with (
        patch('sage.modules.auth.api.verify_refresh_token', return_value={'sub': 'owner'}),
        patch('sage.modules.auth.api.user_service.find_valid_refresh_token', AsyncMock(return_value={'id': 'token'})),
        patch('sage.modules.auth.api.user_service.get_user_by_id', AsyncMock(return_value={'status': 'suspended'})),
        patch('sage.modules.auth.api.user_service.create_refresh_token', AsyncMock()) as create,
    ):
        with pytest.raises(HTTPException) as error:
            await refresh_token(Response(), request)
    assert error.value.status_code == 403
    create.assert_not_awaited()
