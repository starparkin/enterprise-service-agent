"""
Agent 工作流共享状态定义

避免 workflow.py 和 nodes.py 之间的循环导入。
"""

from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """工作流共享状态。

    所有节点通过 TypedDict 读写字段，LangGraph 自动合并返回值。
    total=False 表示所有字段可选，节点按需返回。
    """

    # ---- 基础信息 ----
    user_input: str                     # 用户原始输入
    user_id: str                        # 用户 UUID
    conversation_id: str                # 会话 ID
    thread_id: str                      # LangGraph Thread ID（<=> conversation_id）

    # ---- LLM 推理结果 ----
    intent: str                         # 意图标签：query_order | check_refund | create_ticket | general_qa
    intent_confidence: float            # 意图置信度 0~1
    extracted_params: dict[str, Any]    # LLM 提取的参数
    params_complete: bool               # 参数是否完整
    missing_params: list[str]           # 缺失参数列表
    clarifying_question: str            # 反问用户的问题

    # ---- 工具执行 ----
    selected_tool: str                  # 当前选择的工具名
    tool_calls_made: list[str]          # 本轮已调用的工具名列表
    tool_result: dict[str, Any]         # 最近一次工具执行结果

    # ---- 知识检索 ----
    knowledge_context: str              # RAG 检索到的知识片段
    knowledge_sources: list[dict[str, Any]]  # 知识来源

    # ---- 业务规则 ----
    eligibility: dict[str, Any] | None  # 退款资格检查结果
    policy_context: str                 # 售后政策文本

    # ---- 方案生成 ----
    solution: str                       # LLM 生成的处理方案

    # ---- 审批 ----
    needs_approval: bool                # 是否需要人工审批
    approval_decision: str              # approved | rejected | pending
    approval_reason: str                # 审批意见

    # ---- 控制 ----
    turn_count: int                     # 当前执行轮次
    max_turns: int                      # 最大执行轮次（默认 10）
    error_info: str | None              # 异常信息
    final_response: str                 # 最终给用户的文本响应