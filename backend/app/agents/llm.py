"""
DeepSeek LLM 调用封装

职责：
- 封装 DeepSeek API 调用（兼容 OpenAI SDK）
- 提供 chat / chat_with_tools 统一接口
- 统一错误处理（重试、超时、限流）
- 记录每次调用的 Token 用量和耗时

设计原则：
- 当前阶段暂不依赖 LangChain，直接用 openai SDK
- 接口风格对齐 LangChain BaseChatModel，方便后续迁移
- 所有模型调用都经过此模块，不允许绕过直接调 API
"""

from __future__ import annotations

import time
from typing import Any

import structlog
from openai import AsyncOpenAI
from openai.types.chat import (
    ChatCompletion,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from app.core.config import settings

logger = structlog.get_logger(__name__)

# ============================================================
# 最大重试次数（限流 / 临时服务端错误）
# ============================================================
MAX_RETRIES = 3
RETRY_DELAY_BASE = 2.0  # 指数退避基数（秒）


# ============================================================
# DeepSeek Client（单例）
# ============================================================
_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    """获取或创建 DeepSeek AsyncOpenAI 客户端（单例）。

    首次调用时校验 API Key 是否已配置。
    """
    global _client
    if _client is not None:
        return _client

    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError(
            "DEEPSEEK_API_KEY 未配置，请在 .env 文件中设置 DEEPSEEK_API_KEY=你的key"
        )

    _client = AsyncOpenAI(
        api_key=settings.DEEPSEEK_API_KEY,
        base_url=settings.DEEPSEEK_BASE_URL,
    )
    logger.info(
        "deepseek_client_initialized",
        base_url=settings.DEEPSEEK_BASE_URL,
        model=settings.DEEPSEEK_MODEL,
    )
    return _client


def _reset_client() -> None:
    """重置客户端（仅测试用）。"""
    global _client
    _client = None


# ============================================================
# 核心调用方法
# ============================================================

async def chat(
    messages: list[ChatCompletionMessageParam],
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
    stream: bool = False,
) -> ChatCompletion:
    """调用 DeepSeek 模型完成对话（无工具）。

    Args:
        messages: 标准 OpenAI 消息列表 [{"role": "user", "content": "..."}]
        model: 模型名，默认使用 settings.DEEPSEEK_MODEL
        temperature: 采样温度 (0-2)，越低越确定。工具调用场景推荐 0.1
        max_tokens: 最大输出 token 数
        stream: 是否流式返回（当前封装暂不展开 stream，按需扩展）

    Returns:
        openai.types.chat.ChatCompletion 完整响应

    Raises:
        RuntimeError: API Key 未配置
        TimeoutError: 网络超时（含重试后仍失败）
        APIConnectionError: 无法连接 API
        RateLimitError: 限流（含重试后仍被限）
    """
    return await _call_with_retry(
        messages=messages,
        model=model or settings.DEEPSEEK_MODEL,
        temperature=temperature,
        max_tokens=max_tokens,
        tools=None,
        stream=stream,
    )


async def chat_with_tools(
    messages: list[ChatCompletionMessageParam],
    tools: list[ChatCompletionToolParam],
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 2048,
) -> ChatCompletion:
    """调用 DeepSeek 模型完成工具调用（Function Calling）。

    Args:
        messages: 对话消息列表
        tools: OpenAI 格式的工具定义列表
        model: 模型名
        temperature: 采样温度
        max_tokens: 最大输出 token 数

    Returns:
        ChatCompletion — 检查 response.choices[0].message.tool_calls 获取工具调用

    Raises:
        同 chat()
    """
    return await _call_with_retry(
        messages=messages,
        model=model or settings.DEEPSEEK_MODEL,
        temperature=temperature,
        max_tokens=max_tokens,
        tools=tools,
        stream=False,
    )


# ============================================================
# 内部实现：带重试的 API 调用
# ============================================================

async def _call_with_retry(
    messages: list[ChatCompletionMessageParam],
    model: str,
    temperature: float,
    max_tokens: int,
    tools: list[ChatCompletionToolParam] | None,
    stream: bool,
) -> ChatCompletion:
    """带指数退避重试的底层调用。

    只对可恢复的错误重试：
    - 限流 (429)
    - 服务端错误 (5xx)
    - 网络超时 / 连接错误
    """
    client = _get_client()
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
        try:
            start = time.perf_counter()
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools or None,  # type: ignore[arg-type]
                stream=stream,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000

            # 记录 Token 用量
            usage = response.usage
            if usage:
                logger.info(
                    "llm_call_success",
                    model=model,
                    attempt=attempt + 1,
                    elapsed_ms=round(elapsed_ms, 2),
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                    total_tokens=usage.total_tokens,
                )
            else:
                logger.info(
                    "llm_call_success",
                    model=model,
                    attempt=attempt + 1,
                    elapsed_ms=round(elapsed_ms, 2),
                )

            return response

        except Exception as exc:
            last_error = exc
            exc_name = type(exc).__name__

            # 判断是否可重试
            retryable = _is_retryable(exc)

            logger.warning(
                "llm_call_error",
                model=model,
                attempt=attempt + 1,
                error=exc_name,
                message=str(exc),
                retryable=retryable,
            )

            if not retryable:
                # 不可重试的错误直接抛出（如参数错误 400、权限错误 401）
                raise

            if attempt < MAX_RETRIES - 1:
                delay = RETRY_DELAY_BASE ** (attempt + 1)
                logger.info("llm_retry_wait", delay_s=delay)
                time.sleep(delay)

    # 所有重试均已耗尽
    raise RuntimeError(
        f"DeepSeek API 调用失败，已重试 {MAX_RETRIES} 次。最后错误: {last_error}"
    ) from last_error


def _is_retryable(exc: Exception) -> bool:
    """判断异常是否可通过重试恢复。

    可重试：
    - RateLimitError (429)
    - APITimeoutError / 超时
    - APIConnectionError / 连接失败
    - InternalServerError / 5xx

    不可重试：
    - BadRequestError (400) — 参数错误
    - AuthenticationError (401) — API Key 错误
    - PermissionDeniedError (403) — 无权限
    - NotFoundError (404) — 模型/端点不存在
    """
    exc_name = type(exc).__name__
    retryable_names = {
        "RateLimitError",
        "APITimeoutError",
        "APIConnectionError",
        "InternalServerError",
        "APIStatusError",  # 泛型 status error，可能是 5xx
    }

    if exc_name in retryable_names:
        return True

    # 检查 status_code（某些 SDK 版本用 APIStatusError 包装）
    status_code = getattr(exc, "status_code", None)
    try:
        if status_code is not None and status_code >= 500:
            return True
        if status_code == 429:
            return True
    except TypeError:
        # status_code 可能是 MagicMock 等不可比较类型
        pass

    # 检查超时相关（asyncio.TimeoutError 或 httpx.TimeoutException）
    if "Timeout" in exc_name or "timeout" in str(exc).lower():
        return True

    return False