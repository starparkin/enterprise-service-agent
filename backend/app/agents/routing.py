"""
工作流条件边路由（Phase 6）

所有路由函数：
- route_after_param_check：参数完整性检查后的分支
- route_after_approval_check：审批判断后的分支
- route_on_error：异常处理分支（预留，当前由条件边直接映射）

设计原则：
- 确定性路由：根据 State 字段判断，不依赖 LLM
- 每个路由函数返回字符串键，与图的 conditional_edges 映射匹配
"""

from __future__ import annotations

import structlog
from app.agents.state import AgentState

logger = structlog.get_logger(__name__)


def route_after_param_check(state: AgentState) -> str:
    """参数完整性检查后的路由。

    Returns:
        "tool_selection"  — 参数完整，进入工具选择
        "result_feedback" — 参数不完整，反问用户
        "error_handler"   — 有错误
    """
    error = state.get("error_info")
    if error:
        logger.info("route_to_error", reason="error_info_set")
        return "error_handler"

    if state.get("params_complete"):
        logger.info("route_to_tool_selection")
        return "tool_selection"

    logger.info("route_to_feedback", missing=state.get("missing_params"))
    return "result_feedback"


def route_after_tool_execution(state: AgentState) -> str:
    """工具执行后的路由。

    Returns:
        "tool_selection"      — 继续循环调用工具（未超过 max_turns）
        "knowledge_retrieval" — 工具调用结束，进入知识检索
        "error_handler"       — 有错误
    """
    error = state.get("error_info")
    if error:
        logger.info("route_to_error", reason="error_info_set")
        return "error_handler"

    turn_count = state.get("turn_count", 0)
    max_turns = state.get("max_turns", 10)
    tool_result = state.get("tool_result", {})

    if turn_count < max_turns and tool_result.get("success"):
        logger.info("route_tool_loop", turn=turn_count, max_turns=max_turns)
        return "tool_selection"

    logger.info("route_to_knowledge", turn=turn_count)
    return "knowledge_retrieval"


def route_after_approval_check(state: AgentState) -> str:
    """审批判断后的路由。

    Returns:
        "biz_exec"         — 不需要审批，直接执行业务
        "human_approval"   — 需要审批，进入人工审批节点
        "result_feedback"  — 一般咨询，直接返回结果
        "error_handler"    — 有错误
    """
    error = state.get("error_info")
    if error:
        logger.info("route_to_error", reason="error_info_set")
        return "error_handler"

    if state.get("needs_approval"):
        logger.info("route_to_approval")
        return "human_approval"

    intent = state.get("intent", "")
    if intent in ("create_ticket", "check_refund"):
        logger.info("route_to_biz_exec", intent=intent)
        return "biz_exec"

    logger.info("route_to_feedback", intent=intent)
    return "result_feedback"