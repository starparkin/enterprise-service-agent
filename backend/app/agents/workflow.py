"""
LangGraph 工作流编排（Phase 6）

核心职责：
- 构建 StateGraph（节点 + 条件边）
- 提供 run_workflow / resume_workflow / get_workflow_state 三个入口

设计原则（来自 PROJECT_MASTER.md）：
- 确定性流程优先：明确业务流程用确定性路由，不依赖 LLM
- LLM 用于动态判断：意图识别、参数提取、方案生成等环节
- 工具执行独立：每次工具调用独立记录，方便追踪
"""

from __future__ import annotations

import uuid
import asyncio
from typing import Any

import structlog
import psycopg
from psycopg.rows import dict_row
from langgraph.errors import GraphRecursionError
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import settings
from app.agents.state import AgentState
from app.agents.nodes import (
    user_input_node,
    intent_recognition_node,
    param_extraction_node,
    param_check_node,
    tool_selection_node,
    tool_execution_node,
    knowledge_retrieval_node,
    biz_rule_check_node,
    solution_gen_node,
    approval_check_node,
    human_approval_node,
    biz_exec_node,
    result_feedback_node,
    error_handler_node,
)
from app.agents.routing import (
    route_after_param_check,
    route_after_tool_execution,
    route_after_approval_check,
)

logger = structlog.get_logger(__name__)


# ============================================================
# 图构建
# ============================================================

def build_workflow() -> StateGraph:
    """构建完整的 Agent 状态图。

    Returns:
        已编译但未绑定 Checkpointer 的 StateGraph。
        运行时通过 run_workflow() 注入 Checkpointer。
    """
    builder = StateGraph(AgentState)

    # ---- 注册节点 ----
    builder.add_node("user_input", user_input_node)
    builder.add_node("intent_recognition", intent_recognition_node)
    builder.add_node("param_extraction", param_extraction_node)
    builder.add_node("param_check", param_check_node)
    builder.add_node("tool_selection", tool_selection_node)
    builder.add_node("tool_execution", tool_execution_node)
    builder.add_node("knowledge_retrieval", knowledge_retrieval_node)
    builder.add_node("biz_rule_check", biz_rule_check_node)
    builder.add_node("solution_gen", solution_gen_node)
    builder.add_node("approval_check", approval_check_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_node("biz_exec", biz_exec_node)
    builder.add_node("result_feedback", result_feedback_node)
    builder.add_node("error_handler", error_handler_node)

    # ---- 边：主流程 ----
    builder.add_edge(START, "user_input")
    builder.add_edge("user_input", "intent_recognition")
    builder.add_edge("intent_recognition", "param_extraction")
    builder.add_edge("param_extraction", "param_check")

    # param_check → 条件分支
    builder.add_conditional_edges(
        "param_check",
        route_after_param_check,
        {
            "tool_selection": "tool_selection",
            "result_feedback": "result_feedback",  # 反问用户
            "error_handler": "error_handler",
        },
    )

    # tool_selection → tool_execution（确定性流程，LLM 不参与选工具）
    builder.add_edge("tool_selection", "tool_execution")

    # tool_execution → 条件分支（工具调用循环）
    builder.add_conditional_edges(
        "tool_execution",
        route_after_tool_execution,
        {
            "tool_selection": "tool_selection",
            "knowledge_retrieval": "knowledge_retrieval",
            "error_handler": "error_handler",
        },
    )
    builder.add_edge("knowledge_retrieval", "biz_rule_check")
    builder.add_edge("biz_rule_check", "solution_gen")
    builder.add_edge("solution_gen", "approval_check")

    # approval_check → 条件分支
    builder.add_conditional_edges(
        "approval_check",
        route_after_approval_check,
        {
            "biz_exec": "biz_exec",
            "human_approval": "human_approval",
            "result_feedback": "result_feedback",
            "error_handler": "error_handler",
        },
    )

    # human_approval → biz_exec（审批通过后继续）
    builder.add_edge("human_approval", "biz_exec")
    builder.add_edge("biz_exec", "result_feedback")

    # result_feedback → END
    builder.add_edge("result_feedback", END)

    # 错误处理 → END（每个节点出错可路由到此）
    builder.add_edge("error_handler", END)

    return builder


# ============================================================
# Checkpointer 管理
# ============================================================

_checkpointer: AsyncPostgresSaver | None = None


async def _get_checkpointer() -> AsyncPostgresSaver:
    """获取或创建异步 PostgreSQL Checkpointer（单例）。

    使用 psycopg AsyncConnection + autocommit，避免 CREATE INDEX CONCURRENTLY
    等语句的事务限制。在 Windows 上需要 SelectorEventLoop。
    """
    global _checkpointer
    if _checkpointer is not None:
        return _checkpointer

    conn = await psycopg.AsyncConnection.connect(
        settings.DATABASE_URL.replace("+asyncpg", ""),
        autocommit=True,
        row_factory=dict_row,
    )
    _checkpointer = AsyncPostgresSaver(conn)
    await _checkpointer.setup()
    logger.info("checkpointer_initialized")
    return _checkpointer


async def _get_graph():
    """获取编译后的图（带 Checkpointer）。"""
    checkpointer = await _get_checkpointer()
    return build_workflow().compile(checkpointer=checkpointer)


# ============================================================
# 公共入口
# ============================================================

async def run_workflow(
    user_message: str,
    user_id: str,
    conversation_id: str | None = None,
    max_turns: int = 10,
) -> dict[str, Any]:
    """执行一次工作流。

    Args:
        user_message: 用户输入的自然语言。
        user_id: 当前用户 UUID。
        conversation_id: 会话 ID（None 则自动生成）。
        max_turns: 最大执行轮次。

    Returns:
        最终 State（包含 final_response）。
    """
    if conversation_id is None:
        conversation_id = str(uuid.uuid4())

    initial_state: AgentState = {
        "user_input": user_message,
        "user_id": user_id,
        "conversation_id": conversation_id,
        "thread_id": conversation_id,
        "intent": "",
        "intent_confidence": 0.0,
        "extracted_params": {},
        "params_complete": False,
        "missing_params": [],
        "clarifying_question": "",
        "selected_tool": "",
        "tool_calls_made": [],
        "tool_result": {},
        "knowledge_context": "",
        "knowledge_sources": [],
        "eligibility": None,
        "policy_context": "",
        "solution": "",
        "needs_approval": False,
        "approval_decision": "pending",
        "approval_reason": "",
        "turn_count": 0,
        "max_turns": max_turns,
        "error_info": None,
        "final_response": "",
    }

    config = {"configurable": {"thread_id": conversation_id}}
    graph = await _get_graph()

    logger.info("workflow_start", conversation_id=conversation_id, thread_id=conversation_id)

    try:
        result = await graph.ainvoke(initial_state, config)
        logger.info("workflow_end", conversation_id=conversation_id, turn_count=result.get("turn_count"))
        return result
    except Exception as exc:
        logger.exception("workflow_error", conversation_id=conversation_id, error=str(exc))
        return {
            **initial_state,
            "error_info": str(exc),
            "final_response": "抱歉，系统处理您的请求时出现了错误，请稍后重试。",
        }


async def resume_workflow(
    thread_id: str,
    approval_decision: str,
    approval_reason: str = "",
) -> dict[str, Any]:
    """恢复中断的工作流（人工审批后调用）。

    Args:
        thread_id: 被中断的工作流 Thread ID。
        approval_decision: 审批决定（"approved" | "rejected"）。
        approval_reason: 审批意见。

    Returns:
        恢复后的最终 State。
    """
    from langgraph.types import Command

    config = {"configurable": {"thread_id": thread_id}}
    graph = await _get_graph()

    logger.info("workflow_resume", thread_id=thread_id, decision=approval_decision)

    result = await graph.ainvoke(
        Command(resume={"approval_decision": approval_decision, "approval_reason": approval_reason}),
        config,
    )
    return result


async def get_workflow_state(thread_id: str) -> dict[str, Any] | None:
    """查询工作流当前状态。

    Args:
        thread_id: 工作流 Thread ID。

    Returns:
        当前 State，不存在则返回 None。
    """
    config = {"configurable": {"thread_id": thread_id}}
    graph = await _get_graph()

    try:
        state = await graph.aget_state(config)
        if state is None:
            return None
        return state.values  # type: ignore[no-any-return]
    except Exception:
        return None