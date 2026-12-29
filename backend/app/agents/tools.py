"""
Agent 工具注册框架

职责：
- 定义 ToolDefinition / ToolResult 标准结构
- 提供 ToolRegistry 管理已注册工具
- 生成 OpenAI Function Calling 兼容的 tool schema

设计原则：
- 工具函数自管理数据库会话，注册时不依赖外部 session
- 统一返回 ToolResult，上层（Agent 循环）据此决定下一步
- 简单 dict 注册，不引入 DI 框架
"""

from __future__ import annotations

from dataclasses import dataclass, field
from inspect import signature
from typing import Any, Callable, Coroutine

import structlog

from openai.types.chat import ChatCompletionToolParam

logger = structlog.get_logger(__name__)

# ----- Tool function signature -----
# Each tool is an async function that accepts keyword arguments
# matching its JSON Schema parameters and returns a ToolResult.
ToolFunc = Callable[..., Coroutine[Any, Any, "ToolResult"]]


# ============================================================
# ToolResult
# ============================================================


@dataclass
class ToolResult:
    """工具执行结果 —— Agent 循环的唯一消费格式。

    Attributes:
        success: True 表示工具正常完成，False 表示参数错误 / 数据不存在 / 权限不足等。
        data: 成功时携带业务数据（dict / list / str），由调用方决定展示方式。
        error: 失败时的人类可读错误消息，会直接返回给 LLM。
    """

    success: bool
    data: Any = None
    error: str | None = None

    def to_message(self) -> str:
        """转为 JSON 字符串，作为 tool_result 消息发给 LLM。"""
        import json as _json

        if self.success:
            return _json.dumps(self.data, ensure_ascii=False, default=str)
        return f"错误：{self.error}"


# ============================================================
# ToolDefinition
# ============================================================


@dataclass
class ToolDefinition:
    """一个已注册工具的元数据。

    Attributes:
        name: 工具唯一名称，与 OpenAI tool_choice 匹配。
        description: 供 LLM 阅读的功能描述（中文）。
        parameters: JSON Schema 对象，描述该工具所需参数。
        func: 实际的异步执行函数，签名见 ToolFunc。
        timeout: 工具执行超时（秒），默认 10。
    """

    name: str
    description: str
    parameters: dict[str, Any]
    func: ToolFunc
    timeout: float = 10.0

    def to_openai_schema(self) -> ChatCompletionToolParam:
        """生成 OpenAI Function Calling 格式的工具定义。"""
        return ChatCompletionToolParam(
            type="function",
            function={
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        )


# ============================================================
# ToolRegistry
# ============================================================


class ToolRegistry:
    """Agent 工具注册表。

    用法::

        registry = ToolRegistry()

        @registry.register(
            name="get_order_info",
            description="根据订单号查询订单详细信息...",
            parameters={...},
        )
        async def get_order_info(order_id: str) -> ToolResult:
            ...

        # 或者在模块加载时直接调用 registry.register(ToolDefinition(...))
    """

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    # ---- 注册 ----

    def register(self, definition: ToolDefinition) -> ToolDefinition:
        """直接注册一个 ToolDefinition。"""
        if definition.name in self._tools:
            logger.warning("tool_overwrite", name=definition.name)
        self._tools[definition.name] = definition
        logger.debug("tool_registered", name=definition.name)
        return definition

    def decorator(
        self,
        *,
        name: str,
        description: str,
        parameters: dict[str, Any],
        timeout: float = 10.0,
    ):
        """装饰器：将异步函数注册为工具。

        用法::

            @registry.decorator(
                name="get_order_info",
                description="查询订单",
                parameters={...},
            )
            async def get_order_info(order_id: str) -> ToolResult:
                ...
        """

        def wrap(fn: ToolFunc) -> ToolFunc:
            self.register(
                ToolDefinition(
                    name=name,
                    description=description,
                    parameters=parameters,
                    func=fn,
                    timeout=timeout,
                )
            )
            return fn

        return wrap

    # ---- 查询 ----

    def get(self, name: str) -> ToolDefinition | None:
        """按名称获取工具定义，不存在返回 None。"""
        return self._tools.get(name)

    def list_names(self) -> list[str]:
        """列出所有已注册的工具名称。"""
        return sorted(self._tools.keys())

    # ---- Schema 生成 ----

    def get_openai_schemas(self) -> list[ChatCompletionToolParam]:
        """生成所有已注册工具的 OpenAI Function Calling 工具列表。

        可直接传给 chat_with_tools(tools=...)。
        """
        return [t.to_openai_schema() for t in self._tools.values()]

    # ---- 执行 ----

    async def execute(self, name: str, **params: Any) -> ToolResult:
        """执行一个已注册工具。

        Args:
            name: 工具名称。
            **params: LLM 提取的参数，与工具的 JSON Schema 对应。

        Returns:
            ToolResult: 工具执行结果。
            未注册的工具返回 success=False + 错误消息。
            工具内部异常同样捕获为 success=False。
        """
        tool = self._tools.get(name)
        if tool is None:
            msg = f"未知工具 '{name}'，可用工具：{', '.join(self.list_names())}"
            logger.warning("tool_not_found", name=name, available=self.list_names())
            return ToolResult(success=False, error=msg)

        # 只传入工具函数实际接受的参数（过滤掉 agent loop 注入的 user_id 等）
        func_params = signature(tool.func).parameters
        filtered_params = {k: v for k, v in params.items() if k in func_params}

        logger.info("tool_execute_start", name=name, params=filtered_params)

        try:
            result = await tool.func(**filtered_params)
        except Exception:
            logger.exception("tool_execute_error", name=name, params=params)
            return ToolResult(success=False, error=f"工具 '{name}' 执行异常，请联系管理员。")

        if not isinstance(result, ToolResult):
            logger.error(
                "tool_result_type_error",
                name=name,
                returned_type=type(result).__name__,
            )
            return ToolResult(success=False, error=f"工具 '{name}' 返回类型错误。")

        logger.info(
            "tool_execute_done",
            name=name,
            success=result.success,
        )
        return result


# ============================================================
# Module-level singleton
# ============================================================

# 全局工具注册表，各模块通过 `from app.agents.tools import registry` 引用
registry = ToolRegistry()