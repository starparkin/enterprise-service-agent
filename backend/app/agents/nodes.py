"""
工作流节点实现（Phase 6）

14 个节点，职责明确分离：
- LLM 驱动节点：intent_recognition, param_extraction, solution_gen
- 确定性规则节点：param_check, tool_selection, approval_check, biz_rule_check, biz_exec
- I/O 节点：user_input, tool_execution, knowledge_retrieval, result_feedback
- 控制节点：human_approval, error_handler

设计原则（PROJECT_MASTER.md）：
- 确定性流程优先，LLM 仅用于动态判断
- 每个节点职责单一，输入/输出通过 State 传递
- 工具执行独立，错误通过 State.error_info 传递
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from openai.types.chat import ChatCompletionMessageParam

from app.agents.llm import chat, chat_with_tools
from app.agents.tools import registry
from app.agents.state import AgentState
from app.core.config import settings

logger = structlog.get_logger(__name__)

# ============================================================
# LLM 提示词模板
# ============================================================

INTENT_PROMPT = """你是一个意图识别助手。分析用户消息，判断意图类别。

意图类别（只能选择以下之一）：
- query_order：用户想查询订单信息
- check_refund：用户想了解退款资格或退货政策
- create_ticket：用户想创建售后工单（退款/退货/换货/投诉）
- general_qa：一般性咨询（打招呼、闲聊、公司介绍等）

请以严格的 JSON 格式返回，不要包含额外文字：
{{"intent": "意图类别", "confidence": 0.95}}

用户消息：{user_input}"""


PARAM_EXTRACTION_PROMPTS: dict[str, str] = {
    "query_order": """从用户消息中提取订单查询所需参数。

JSON Schema:
{{"order_id": "订单号"}}

用户消息：{user_input}
用户已有的参数：{existing_params}

请以严格的 JSON 格式返回提取的参数。返回空对象 {{}} 如果没有可提取的参数。""",

    "check_refund": """从用户消息中提取退款资格检查所需参数。

JSON Schema:
{{"order_id": "订单号"}}

用户消息：{user_input}
用户已有的参数：{existing_params}

请以严格的 JSON 格式返回。返回空对象 {{}} 如果没有可提取的参数。""",

    "create_ticket": """从用户消息中提取创建工单所需参数。

JSON Schema:
{{"order_id": "关联订单号", "ticket_type": "refund/return/exchange/complaint", "reason": "申请原因", "description": "详细描述"}}

用户消息：{user_input}
用户已有的参数：{existing_params}

请以严格的 JSON 格式返回。""",

    "general_qa": "{}",
}


SOLUTION_PROMPT = """你是一个专业的电商客服助手。基于以下信息，为用户生成一个友好、专业的回复。

用户意图：{intent}
工具执行结果：{tool_result}
知识库参考：{knowledge_context}
业务规则判断：{eligibility}
售后政策：{policy_context}

请生成一个完整的中文回复，包含：
1. 对用户问题的回应
2. 具体的操作建议或信息
3. 如果需要用户提供更多信息，主动询问

注意：
- 不要虚构任何你无法确认的信息
- 涉及金额、日期等敏感信息，必须使用工具返回的精确值
- 保持友好、耐心的客服语气"""


# ============================================================
# Helpers
# ============================================================

async def _call_llm(prompt: str, temperature: float = 0.1) -> str:
    """调用 LLM 获取文本回复。"""
    messages: list[ChatCompletionMessageParam] = [
        {"role": "user", "content": prompt},
    ]
    response = await chat(messages=messages, temperature=temperature)
    return response.choices[0].message.content or ""


def _parse_json(response: str) -> dict[str, Any]:
    """安全解析 LLM 返回的 JSON。"""
    # 移除可能的 markdown 代码块包裹
    text = response.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:] if lines[0].startswith("```") else lines
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试从文本中提取 JSON 对象
        import re
        match = re.search(r"\{[^{}]*\}", text)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        return {}


# ============================================================
# Node 1: user_input
# ============================================================

async def user_input_node(state: AgentState) -> dict[str, Any]:
    """用户输入节点：验证输入，初始化轮次计数。

    职责：
    - 检查 user_input 是否为空
    - 递增 turn_count
    - 超过 max_turns → 设置 error_info
    """
    turn = state.get("turn_count", 0) + 1
    max_turns = state.get("max_turns", 10)

    if turn > max_turns:
        logger.warning("max_turns_exceeded", turn=turn, max_turns=max_turns)
        return {
            "turn_count": turn,
            "error_info": f"超过最大执行轮次（{max_turns}），已终止。",
            "final_response": "抱歉，处理步骤较多，建议您重新描述问题或联系人工客服。",
        }

    user_input = state.get("user_input", "")
    if not user_input or not user_input.strip():
        return {
            "turn_count": turn,
            "error_info": "用户输入为空。",
            "final_response": "请描述您的问题，我会尽力帮助您。",
        }

    logger.info("user_input_node", input=user_input[:100], turn=turn)
    return {"turn_count": turn}


# ============================================================
# Node 2: intent_recognition
# ============================================================

async def intent_recognition_node(state: AgentState) -> dict[str, Any]:
    """意图识别节点：使用 LLM 分类用户意图。"""
    error = state.get("error_info")
    if error:
        return {}

    user_input = state["user_input"]
    prompt = INTENT_PROMPT.format(user_input=user_input)

    try:
        response = await _call_llm(prompt)
        result = _parse_json(response)
        intent = str(result.get("intent", "general_qa"))
        confidence = float(result.get("confidence", 0.5))

        logger.info("intent_recognized", intent=intent, confidence=confidence)
        return {"intent": intent, "intent_confidence": confidence}
    except Exception as exc:
        logger.error("intent_recognition_error", error=str(exc))
        return {"intent": "general_qa", "intent_confidence": 0.3}


# ============================================================
# Node 3: param_extraction
# ============================================================

async def param_extraction_node(state: AgentState) -> dict[str, Any]:
    """参数提取节点：使用 LLM 从用户消息中提取结构化参数。

    职责：
    - 根据 intent 选择对应的 prompt
    - 调用 LLM 提取参数
    - 与已有 extracted_params 合并
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "general_qa")
    user_input = state["user_input"]
    existing = json.dumps(state.get("extracted_params", {}), ensure_ascii=False)

    prompt_template = PARAM_EXTRACTION_PROMPTS.get(intent, "{}")
    if prompt_template == "{}":
        # general_qa 不需要参数
        return {"extracted_params": {}, "params_complete": True, "missing_params": []}

    prompt = prompt_template.format(user_input=user_input, existing_params=existing)

    try:
        response = await _call_llm(prompt)
        new_params = _parse_json(response)

        # 合并参数
        merged = dict(state.get("extracted_params", {}))
        merged.update({k: v for k, v in new_params.items() if v})

        logger.info("params_extracted", intent=intent, params=list(merged.keys()))
        return {"extracted_params": merged}
    except Exception as exc:
        logger.error("param_extraction_error", error=str(exc))
        return {}


# ============================================================
# Node 4: param_check
# ============================================================

# 每种意图的必需参数
_REQUIRED_PARAMS: dict[str, list[str]] = {
    "query_order": ["order_id"],
    "check_refund": ["order_id"],
    "create_ticket": ["ticket_type", "reason"],
    "general_qa": [],
}


async def param_check_node(state: AgentState) -> dict[str, Any]:
    """参数完整性检查节点：确定性规则，不依赖 LLM。

    职责：
    - 根据 intent 判断必需参数是否完整
    - 不完整时生成 clarifying_question 反问用户
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "general_qa")
    params = state.get("extracted_params", {})
    required = _REQUIRED_PARAMS.get(intent, [])

    missing = [p for p in required if not params.get(p)]

    if not missing:
        return {"params_complete": True, "missing_params": [], "clarifying_question": ""}

    # 生成反问
    param_labels: dict[str, str] = {
        "order_id": "订单号",
        "ticket_type": "工单类型（退款/退货/换货/投诉）",
        "reason": "申请原因",
    }
    missing_labels = [param_labels.get(p, p) for p in missing]

    question = f"为了更好地帮助您，请提供以下信息：{'、'.join(missing_labels)}。"
    logger.info("params_incomplete", intent=intent, missing=missing)
    return {
        "params_complete": False,
        "missing_params": missing,
        "clarifying_question": question,
        "final_response": question,
    }


# ============================================================
# Node 5: tool_selection
# ============================================================

# 意图 → 首步工具映射（确定性规则）
_INTENT_TOOL_MAP: dict[str, str] = {
    "query_order": "get_order_info",
    "check_refund": "get_order_info",        # 第一步：先查订单
    "create_ticket": "create_after_sales_ticket",
    "general_qa": "",
}

# 多步工具调用链（仅 check_refund 需要两步）
_TOOL_CHAIN: dict[str, list[str]] = {
    "check_refund": ["get_order_info", "check_refund_eligibility"],
}


async def tool_selection_node(state: AgentState) -> dict[str, Any]:
    """工具选择节点：根据意图和已调用工具选择下一步。

    职责：
    - 首次：根据 intent 查找首步工具
    - 循环：根据 tool_calls_made 选择链中下一步工具
    - general_qa 不需要工具
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "general_qa")
    tool_calls_made = state.get("tool_calls_made", [])

    # 多步工具链：按顺序选择
    chain = _TOOL_CHAIN.get(intent, [_INTENT_TOOL_MAP.get(intent, "")])
    for tool in chain:
        if tool and tool not in tool_calls_made:
            logger.info("tool_selected", intent=intent, tool=tool, step=len(tool_calls_made) + 1)
            return {"selected_tool": tool}

    # 所有工具已调用
    logger.info("tool_selected", intent=intent, tool="(done)", step=len(tool_calls_made))
    return {"selected_tool": ""}


# ============================================================
# Node 6: tool_execution
# ============================================================

async def tool_execution_node(state: AgentState) -> dict[str, Any]:
    """工具执行节点：调用 ToolRegistry 执行选定的工具。

    职责：
    - 从 extracted_params 传参给工具
    - 注入 user_id
    - 记录 tool_calls_made 并递增 turn_count
    - 工具执行失败 → 设置 error_info
    - selected_tool 为空时跳过
    """
    error = state.get("error_info")
    if error:
        return {}

    tool_name = state.get("selected_tool", "")
    if not tool_name:
        logger.info("tool_execution_skipped", reason="no tool selected")
        return {"tool_result": {}, "tool_calls_made": [], "turn_count": state.get("turn_count", 0) + 1}

    params = dict(state.get("extracted_params", {}))
    params["user_id"] = state.get("user_id", "")
    tool_calls_made = list(state.get("tool_calls_made", []))
    turn_count = state.get("turn_count", 0) + 1

    logger.info("tool_execute", tool=tool_name, params={k: v for k, v in params.items() if k != "user_id"}, turn=turn_count)

    try:
        result = await registry.execute(tool_name, **params)
        tool_calls_made.append(tool_name)

        tool_data = json.loads(result.to_message()) if result.success else {"error": result.error}

        return {
            "tool_result": {"success": result.success, "data": tool_data, "tool": tool_name},
            "tool_calls_made": tool_calls_made,
            "turn_count": turn_count,
        }
    except Exception as exc:
        logger.error("tool_execution_error", tool=tool_name, error=str(exc))
        return {
            "tool_result": {"success": False, "error": str(exc), "tool": tool_name},
            "tool_calls_made": tool_calls_made + [tool_name],
            "turn_count": turn_count,
            "error_info": f"工具 {tool_name} 执行失败：{exc}",
        }


# ============================================================
# Node 7: knowledge_retrieval
# ============================================================

async def knowledge_retrieval_node(state: AgentState) -> dict[str, Any]:
    """知识检索节点：从 RAG 知识库混合检索相关文档。

    职责：
    - 根据 user_input 调用 hybrid_search()（向量 + 关键词 + Rerank）
    - 格式化检索结果为 knowledge_context（含来源引用）
    - RAG 不可用时降级（设为空，不阻塞流水线）
    """
    error = state.get("error_info")
    if error:
        return {}

    user_input = state.get("user_input", "")

    try:
        from app.core.database import AsyncSessionLocal
        from app.rag.hybrid import hybrid_search
        from app.rag.retrieval import format_citation

        async with AsyncSessionLocal() as db:
            results = await hybrid_search(
                db, user_input, top_k=3,
                vector_weight=0.7, keyword_weight=0.3, apply_rerank=True,
            )

        if not results:
            logger.info("rag_no_results")
            return {"knowledge_context": "未找到相关的企业政策文档。", "knowledge_sources": []}

        context = format_citation(results, max_length=2000)
        sources = [
            {"title": r.document_title, "score": r.score, "chunk_id": str(r.chunk_id)}
            for r in results
        ]

        logger.info("rag_retrieved", results_count=len(results), sources=sources)
        return {"knowledge_context": context, "knowledge_sources": sources}

    except Exception as exc:
        logger.warning("rag_unavailable", error=str(exc))
        return {"knowledge_context": "知识库暂时不可用。", "knowledge_sources": []}


# ============================================================
# Node 8: biz_rule_check
# ============================================================

async def biz_rule_check_node(state: AgentState) -> dict[str, Any]:
    """业务规则判断节点：检查退款资格、售后政策。

    职责：
    - 如果 intent 是 check_refund → 解析 tool_result 为 eligibility
    - 查询售后政策（search_after_sales_policy）作为 policy_context
    - 其他意图跳过
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "")
    tool_result = state.get("tool_result", {})

    updates: dict[str, Any] = {}

    # 检查退款资格
    if intent == "check_refund" and tool_result.get("success"):
        data = tool_result.get("data", {})
        if isinstance(data, dict):
            updates["eligibility"] = {
                "eligible": data.get("eligible", False),
                "reason": data.get("reason", ""),
                "estimated_refund_amount": data.get("estimated_refund_amount"),
                "elapsed_days": data.get("elapsed_days"),
                "return_window_days": data.get("return_window_days"),
            }
        else:
            updates["eligibility"] = {"eligible": False, "reason": "无法判断退款资格。"}

    # 查询售后政策
    try:
        params = state.get("extracted_params", {})
        result = await registry.execute("search_after_sales_policy", keyword=params.get("reason", ""))
        if result.success:
            policy_data = result.to_message()
            updates["policy_context"] = policy_data if len(policy_data) < 2000 else policy_data[:2000]
        else:
            updates["policy_context"] = "暂无相关售后政策。"
    except Exception as exc:
        logger.warning("policy_search_error", error=str(exc))
        updates["policy_context"] = "售后政策查询暂时不可用。"

    logger.info("biz_rule_check", intent=intent, eligibility=updates.get("eligibility"))
    return updates


# ============================================================
# Node 9: solution_gen
# ============================================================

async def solution_gen_node(state: AgentState) -> dict[str, Any]:
    """方案生成节点：使用 LLM 基于所有上下文生成回复。

    职责：
    - 将 tool_result、knowledge_context、eligibility、policy_context 注入 prompt
    - 调用 LLM 生成结构化回复
    - LLM 失败时生成兜底回复
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "general_qa")
    tool_result = json.dumps(state.get("tool_result", {}), ensure_ascii=False, indent=2)
    knowledge = state.get("knowledge_context", "无")
    eligibility = json.dumps(state.get("eligibility"), ensure_ascii=False, indent=2) if state.get("eligibility") else "无"
    policy = state.get("policy_context", "无")

    prompt = SOLUTION_PROMPT.format(
        intent=intent,
        tool_result=tool_result,
        knowledge_context=knowledge,
        eligibility=eligibility,
        policy_context=policy,
    )

    try:
        solution = await _call_llm(prompt, temperature=0.3)
        logger.info("solution_generated", length=len(solution))
        return {"solution": solution, "final_response": solution}
    except Exception as exc:
        logger.error("solution_gen_error", error=str(exc))
        fallback = "我已收到您的请求，会尽快为您处理。如有紧急需求，请联系人工客服。"
        return {"solution": fallback, "final_response": fallback}


# ============================================================
# Node 10: approval_check
# ============================================================

# 需要审批的操作类型
_APPROVAL_REQUIRED_OPERATIONS = {
    "create_ticket",   # 创建工单可能需要审批
    "check_refund",    # 退款金额较大时需要审批
}

# 退款金额阈值（元），超过此值需要审批
_REFUND_APPROVAL_THRESHOLD = 500


async def approval_check_node(state: AgentState) -> dict[str, Any]:
    """审批判断节点：确定性规则，判断当前操作是否需要人工审批。

    审批规则：
    - create_ticket（投诉类除外）→ 不需要审批
    - check_refund 且退款金额 > 阈值 → 需要审批
    - 其他操作 → 不需要审批
    """
    error = state.get("error_info")
    if error:
        return {}

    intent = state.get("intent", "")
    extracted_params = state.get("extracted_params", {})
    eligibility = state.get("eligibility")

    # 投诉类工单不需要审批
    if intent == "create_ticket" and extracted_params.get("ticket_type") != "complaint":
        return {"needs_approval": False}

    # 退款金额是否超过阈值
    if intent == "check_refund" and eligibility:
        eligible = eligibility.get("eligible", False)
        amount_str = eligibility.get("estimated_refund_amount", "0")
        try:
            amount = float(amount_str) if amount_str else 0
        except (ValueError, TypeError):
            amount = 0

        if eligible and amount >= _REFUND_APPROVAL_THRESHOLD:
            logger.info("approval_required", amount=amount, threshold=_REFUND_APPROVAL_THRESHOLD)
            return {"needs_approval": True}

    logger.info("approval_not_required", intent=intent)
    return {"needs_approval": False}


# ============================================================
# Node 11: human_approval
# ============================================================

async def human_approval_node(state: AgentState) -> dict[str, Any]:
    """人工审批节点：使用 LangGraph interrupt() 暂停工作流。

    职责：
    - 调用 interrupt() 挂起工作流
    - 保存当前状态到 Checkpoint
    - 等待 resume_workflow() 注入审批结果
    """
    from langgraph.types import interrupt

    solution = state.get("solution", "")
    eligibility = state.get("eligibility", {})

    # 构造审批请求
    approval_payload = {
        "message": "有敏感操作需要审批",
        "solution": solution,
        "eligibility": eligibility,
        "thread_id": state.get("thread_id", ""),
        "approval_items": [
            {
                "type": "refund_approval",
                "amount": eligibility.get("estimated_refund_amount", "未知"),
                "reason": eligibility.get("reason", ""),
            }
        ],
    }

    logger.info("workflow_interrupted", thread_id=state.get("thread_id"))

    # interrupt() 挂起工作流，等待 resume
    decision = interrupt(approval_payload)

    # 恢复后 decision 来自 Command(resume=...)
    if isinstance(decision, dict):
        approved = decision.get("approval_decision", "rejected")
        reason = decision.get("approval_reason", "")
    else:
        approved = "rejected"
        reason = ""

    logger.info("approval_resumed", decision=approved, reason=reason)
    return {
        "approval_decision": approved,
        "approval_reason": reason,
    }


# ============================================================
# Node 12: biz_exec
# ============================================================

async def biz_exec_node(state: AgentState) -> dict[str, Any]:
    """业务执行节点：执行实际的业务操作。

    职责：
    - 根据 intent 和审批结果决定是否执行
    - 审批被拒绝 → 生成拒绝回复
    - 审批通过 → 执行 create_after_sales_ticket 或 submit_refund_request
    - general_qa / query_order → 无需执行业务，跳过
    """
    error = state.get("error_info")
    if error:
        return {}

    # 审批被拒绝
    if state.get("approval_decision") == "rejected":
        return {
            "final_response": f"您的申请已被审批拒绝。理由：{state.get('approval_reason', '未提供')}。如有疑问，请联系人工客服。",
        }

    intent = state.get("intent", "")
    params = state.get("extracted_params", {})
    user_id = state.get("user_id", "")

    # 只有 create_ticket 需要实际执行业务操作
    if intent != "create_ticket":
        return {}

    try:
        result = await registry.execute(
            "create_after_sales_ticket",
            user_id=user_id,
            ticket_type=params.get("ticket_type", "complaint"),
            reason=params.get("reason", "未提供原因"),
            order_id=params.get("order_id"),
            description=params.get("description", ""),
        )

        if result.success:
            data_str = result.to_message()
            return {
                "final_response": f"工单创建成功！\n\n{data_str}\n\n我们会尽快处理，请耐心等待。",
            }
        else:
            return {
                "final_response": f"工单创建失败：{result.error}。请稍后重试或联系人工客服。",
            }
    except Exception as exc:
        logger.error("biz_exec_error", error=str(exc))
        return {
            "error_info": str(exc),
            "final_response": "抱歉，创建工单时出现了错误，请稍后重试。",
        }


# ============================================================
# Node 13: result_feedback
# ============================================================

async def result_feedback_node(state: AgentState) -> dict[str, Any]:
    """结果反馈节点：确保 final_response 有值。

    职责：
    - 如果有 final_response → 直接返回
    - 如果没有 → 使用 solution
    - 都没有 → 兜底文案
    """
    final = state.get("final_response", "")
    if final:
        logger.info("result_feedback", length=len(final))
        return {}

    solution = state.get("solution", "")
    if solution:
        logger.info("result_feedback_from_solution", length=len(solution))
        return {"final_response": solution}

    fallback = "感谢您的咨询。如需进一步帮助，请提供更多信息。"
    logger.warning("result_feedback_fallback")
    return {"final_response": fallback}


# ============================================================
# Node 14: error_handler
# ============================================================

async def error_handler_node(state: AgentState) -> dict[str, Any]:
    """异常处理节点：统一错误兜底。

    职责：
    - 根据 error_info 生成用户友好的错误消息
    - 记录错误日志
    """
    error = state.get("error_info", "未知错误")
    logger.error("workflow_error_handler", error_info=error)

    if state.get("final_response"):
        return {}

    return {
        "final_response": f"抱歉，系统处理您的请求时出现了问题。请稍后重试或联系人工客服。",
    }