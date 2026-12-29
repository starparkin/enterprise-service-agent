"""
Agent 工具调用循环（任务 4.7）

核心流程:
    用户消息 → LLM（带工具）→ tool_calls? → 执行工具 → 结果回传 LLM → 文本回复

职责：
- 编排 LLM 与工具之间的多轮交互
- 管理对话上下文（注入到 LLM 调用）
- 控制最大迭代次数，防止无限循环
- 统一返回 AgentResponse
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import structlog
from openai.types.chat import ChatCompletionMessageParam

from app.agents.conversation import conversations
from app.agents.llm import chat_with_tools
from app.agents.tools import ToolResult, registry

logger = structlog.get_logger(__name__)

# Agent 系统提示词
SYSTEM_PROMPT = """你是一个专业的电商售后客服助手。你的职责是帮助用户解决售后问题：

1. 根据用户的问题，选择合适的工具获取信息
2. 如果用户提供了订单号，先查询订单详情
3. 如果用户询问退款，先检查退款资格，再引导用户创建工单
4. 当缺少必要信息时，主动向用户询问（如订单号、工单类型）
5. 用友好、专业的语气回复用户
6. 回复使用中文

可用工具：
- 查订单: get_order_info, get_order_list
- 查物流: get_logistics_info
- 查商品: get_product_info
- 查售后政策: search_after_sales_policy
- 退款资格检查: check_refund_eligibility
- 创建工单: create_after_sales_ticket
- 提交退款: submit_refund_request
- 查工单: get_ticket_status
- 查退款: get_refund_status"""

MAX_ITERATIONS = 5


@dataclass
class AgentResponse:
    """Agent 循环的最终响应。"""
    message: str                                    # 最终给用户的文本回复
    conversation_id: str                            # 会话 ID
    tool_calls_made: list[str] = field(default_factory=list)  # 本轮调用了哪些工具
    iterations: int = 0                             # LLM 调用次数


async def run_agent(
    user_message: str,
    user_id: str,
    conversation_id: str | None = None,
) -> AgentResponse:
    """执行一次 Agent 交互。

    Args:
        user_message: 用户输入的自然语言消息。
        user_id: 当前用户 UUID 字符串，工具执行时注入。
        conversation_id: 会话 ID，None 则自动生成新会话。

    Returns:
        AgentResponse: 最终回复和元数据。
    """
    if conversation_id is None:
        conversation_id = str(uuid.uuid4())

    # 1) 记录用户消息
    conversations.add(conversation_id, "user", user_message)

    # 2) 构建消息列表
    history = conversations.get_history(conversation_id)
    history = conversations.trim_to_fit(history, max_tokens=6000)

    messages: list[ChatCompletionMessageParam] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *history,
    ]

    # 3) 获取工具 schema
    tools = registry.get_openai_schemas()

    tool_calls_made: list[str] = []
    final_text: str | None = None

    # 4) Agent 循环
    for iteration in range(1, MAX_ITERATIONS + 1):
        logger.info("agent_iteration", conversation_id=conversation_id, iteration=iteration)

        try:
            response = await chat_with_tools(
                messages=messages,
                tools=tools,
                temperature=0.1,
            )
        except RuntimeError as e:
            logger.error("agent_llm_error", error=str(e))
            final_text = "抱歉，AI 服务暂时不可用，请稍后重试。"
            break

        choice = response.choices[0]
        msg = choice.message

        # 4a) LLM 返回文本 → 结束
        if choice.finish_reason == "stop" or (msg.content and not msg.tool_calls):
            final_text = msg.content or ""
            conversations.add(conversation_id, "assistant", final_text)
            break

        # 4b) LLM 返回 tool_calls → 执行工具
        if msg.tool_calls:
            # 记录 assistant 消息（含 tool_calls）
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
            messages.append(assistant_msg)  # type: ignore[arg-type]
            conversations.add(conversation_id, "assistant", msg.content,
                            tool_calls=assistant_msg["tool_calls"])

            # 执行每个工具
            for tc in msg.tool_calls:
                tool_name = tc.function.name
                tool_calls_made.append(tool_name)

                # 解析参数
                import json as _json
                try:
                    params = _json.loads(tc.function.arguments)
                except _json.JSONDecodeError:
                    params = {}

                # 注入 user_id
                params["user_id"] = user_id

                # 执行
                result: ToolResult = await registry.execute(tool_name, **params)

                # 将工具结果加入消息列表
                tool_msg: dict[str, Any] = {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result.to_message(),
                }
                messages.append(tool_msg)  # type: ignore[arg-type]
                conversations.add(
                    conversation_id, "tool", result.to_message(),
                    tool_call_id=tc.id, name=tool_name,
                )

            # 继续循环，让 LLM 看工具结果后决定下一步
            continue

        # 4c) 其他 finish_reason → 结束
        final_text = msg.content or "抱歉，我无法处理您的请求。"
        conversations.add(conversation_id, "assistant", final_text)
        break

    # 5) 兜底
    if final_text is None:
        final_text = "抱歉，处理超时，请稍后重试。"
        conversations.add(conversation_id, "assistant", final_text)

    return AgentResponse(
        message=final_text,
        conversation_id=conversation_id,
        tool_calls_made=tool_calls_made,
        iterations=min(iteration, MAX_ITERATIONS),
    )