"""
LLM 封装单元测试

测试场景：
- API Key 缺失时的错误提示
- 基本 chat 调用
- chat_with_tools 工具调用
- 重试机制（mock 网络错误）
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from openai.types.chat import (
    ChatCompletion,
    ChatCompletionMessage,
    ChatCompletionMessageToolCall,
    ChatCompletionToolParam,
)
from openai.types.chat.chat_completion import Choice
from openai.types.completion_usage import CompletionUsage


# ============================================================
# 1. API Key 缺失测试
# ============================================================

@pytest.mark.asyncio
async def test_missing_api_key_raises_runtime_error(monkeypatch):
    """DEEPSEEK_API_KEY 为空时应抛出明确的 RuntimeError。"""
    from app.agents.llm import _reset_client

    _reset_client()  # 确保重建 client

    # 临时清空 API Key
    monkeypatch.setattr("app.agents.llm.settings.DEEPSEEK_API_KEY", "")

    from app.agents.llm import chat

    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY 未配置"):
        await chat(messages=[{"role": "user", "content": "hello"}])


# ============================================================
# 2. 基本 chat 调用（mock）
# ============================================================

def _make_mock_response(
    content: str | None = None,
    tool_calls: list[ChatCompletionMessageToolCall] | None = None,
    finish_reason: str = "stop",
    usage: dict | None = None,
) -> ChatCompletion:
    """构造一个 mock ChatCompletion 对象。"""
    msg = ChatCompletionMessage(
        role="assistant",
        content=content,
        tool_calls=tool_calls,
    )
    choice = Choice(index=0, message=msg, finish_reason=finish_reason)
    usage_obj = CompletionUsage(
        prompt_tokens=usage.get("prompt_tokens", 10) if usage else 10,
        completion_tokens=usage.get("completion_tokens", 5) if usage else 5,
        total_tokens=usage.get("total_tokens", 15) if usage else 15,
    )
    return ChatCompletion(
        id="test-id",
        created=123456,
        model="deepseek-chat",
        object="chat.completion",
        choices=[choice],
        usage=usage_obj,
    )


@pytest.mark.asyncio
async def test_chat_returns_response(monkeypatch):
    """基本 chat 调用应返回包含回复内容的 ChatCompletion。"""
    from app.agents.llm import _reset_client

    _reset_client()

    mock_client = AsyncMock()
    mock_client.chat.completions.create.return_value = _make_mock_response(
        content="你好！"
    )
    monkeypatch.setattr("app.agents.llm._get_client", lambda: mock_client)

    from app.agents.llm import chat

    response = await chat(messages=[{"role": "user", "content": "你好"}])

    assert response.choices[0].message.content == "你好！"
    assert response.usage.total_tokens == 15


# ============================================================
# 3. chat_with_tools 调用（mock）
# ============================================================

def _make_tool_call(name: str, arguments: str) -> ChatCompletionMessageToolCall:
    """构造一个 ChatCompletionMessageToolCall 对象。"""
    return ChatCompletionMessageToolCall(
        id="call_001",
        type="function",
        function={"name": name, "arguments": arguments},  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_chat_with_tools_returns_tool_calls(monkeypatch):
    """Function Calling 应返回 tool_calls。"""
    from app.agents.llm import _reset_client

    _reset_client()

    mock_response = _make_mock_response(
        content=None,
        tool_calls=[
            _make_tool_call("get_order_info", '{"order_id": "123"}'),
        ],
        finish_reason="tool_calls",
    )

    mock_client = AsyncMock()
    mock_client.chat.completions.create.return_value = mock_response
    monkeypatch.setattr("app.agents.llm._get_client", lambda: mock_client)

    from app.agents.llm import chat_with_tools

    tools: list[ChatCompletionToolParam] = [
        {
            "type": "function",
            "function": {
                "name": "get_order_info",
                "description": "查询订单信息",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "订单号"}
                    },
                    "required": ["order_id"],
                },
            },
        }
    ]

    response = await chat_with_tools(
        messages=[{"role": "user", "content": "查订单123"}],
        tools=tools,
    )

    assert response.choices[0].message.tool_calls is not None
    assert len(response.choices[0].message.tool_calls) == 1
    assert response.choices[0].message.tool_calls[0].function.name == "get_order_info"
    assert response.choices[0].finish_reason == "tool_calls"


# ============================================================
# 4. 重试机制测试
# ============================================================

@pytest.mark.asyncio
async def test_retry_on_rate_limit(monkeypatch):
    """限流错误应触发重试，最终成功返回。"""
    from app.agents.llm import _reset_client, MAX_RETRIES

    _reset_client()

    from openai import RateLimitError

    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_response.text = "rate limited"

    mock_client = AsyncMock()

    # 前两次返回限流错误，第三次成功
    mock_client.chat.completions.create.side_effect = [
        RateLimitError("rate limited", response=mock_response, body=None),
        RateLimitError("rate limited", response=mock_response, body=None),
        _make_mock_response(content="重试后成功"),
    ]

    monkeypatch.setattr("app.agents.llm._get_client", lambda: mock_client)
    # 缩短重试延迟，加速测试
    monkeypatch.setattr("app.agents.llm.RETRY_DELAY_BASE", 0.01)
    monkeypatch.setattr("app.agents.llm.time.sleep", lambda x: None)

    from app.agents.llm import chat

    response = await chat(messages=[{"role": "user", "content": "test"}])

    # 确认被调用了 3 次（2 次失败 + 1 次成功）
    assert mock_client.chat.completions.create.call_count == MAX_RETRIES
    assert response.choices[0].message.content == "重试后成功"


@pytest.mark.asyncio
async def test_retry_exhausted_raises_runtime_error(monkeypatch):
    """所有重试均失败后应抛出 RuntimeError。"""
    from app.agents.llm import _reset_client

    _reset_client()

    from openai import RateLimitError

    mock_response = MagicMock()
    mock_response.status_code = 429

    mock_client = AsyncMock()
    mock_client.chat.completions.create.side_effect = RateLimitError(
        "always rate limited", response=mock_response, body=None
    )

    monkeypatch.setattr("app.agents.llm._get_client", lambda: mock_client)
    monkeypatch.setattr("app.agents.llm.RETRY_DELAY_BASE", 0.01)
    monkeypatch.setattr("app.agents.llm.time.sleep", lambda x: None)

    from app.agents.llm import chat

    with pytest.raises(RuntimeError, match="已重试"):
        await chat(messages=[{"role": "user", "content": "test"}])


@pytest.mark.asyncio
async def test_no_retry_on_bad_request(monkeypatch):
    """参数错误 (400) 不应重试，直接抛出。"""
    from app.agents.llm import _reset_client

    _reset_client()

    from openai import BadRequestError

    mock_response = MagicMock()
    mock_response.status_code = 400

    mock_client = AsyncMock()
    mock_client.chat.completions.create.side_effect = BadRequestError(
        "bad request", response=mock_response, body=None
    )

    monkeypatch.setattr("app.agents.llm._get_client", lambda: mock_client)
    monkeypatch.setattr("app.agents.llm.RETRY_DELAY_BASE", 0.01)
    monkeypatch.setattr("app.agents.llm.time.sleep", lambda x: None)

    from app.agents.llm import chat

    with pytest.raises(BadRequestError):
        await chat(messages=[{"role": "user", "content": "test"}])

    # 只调用了一次，没有重试
    assert mock_client.chat.completions.create.call_count == 1