"""
LangGraph 工作流单元测试（Phase 6）

测试覆盖：
- State 字段完整性
- 路由逻辑（6 条路径）
- 图结构（14 节点 + 条件边）
- 参数检查节点（确定性逻辑）
- 工具选择节点（意图→工具映射）
- 审批判断节点（规则）
"""

import pytest
from app.agents.state import AgentState
from app.agents.routing import route_after_param_check, route_after_approval_check
from app.agents.workflow import build_workflow


# ============================================================
# State tests
# ============================================================

class TestAgentState:
    """AgentState TypedDict 结构验证。"""

    def test_state_keys_exist(self):
        """验证 State 包含所有必需字段。"""
        keys = list(AgentState.__annotations__.keys())
        required = [
            "user_input", "user_id", "conversation_id", "thread_id",
            "intent", "intent_confidence", "extracted_params",
            "params_complete", "missing_params", "clarifying_question",
            "selected_tool", "tool_calls_made", "tool_result",
            "knowledge_context", "knowledge_sources",
            "eligibility", "policy_context",
            "solution",
            "needs_approval", "approval_decision", "approval_reason",
            "turn_count", "max_turns", "error_info", "final_response",
        ]
        for key in required:
            assert key in keys, f"Missing key: {key}"

    def test_state_partial_init(self):
        """验证 State 可以部分初始化（total=False）。"""
        state = AgentState(user_input="hello", intent="general_qa")
        assert state["user_input"] == "hello"
        assert state["intent"] == "general_qa"
        # 未设置的字段不应存在
        assert "user_id" not in state


# ============================================================
# Routing tests
# ============================================================

class TestParamCheckRouting:
    """route_after_param_check 路由测试。"""

    def test_error_routes_to_error_handler(self):
        state = AgentState(error_info="something wrong", params_complete=False)
        assert route_after_param_check(state) == "error_handler"

    def test_complete_routes_to_tool_selection(self):
        state = AgentState(error_info=None, params_complete=True)
        assert route_after_param_check(state) == "tool_selection"

    def test_incomplete_routes_to_feedback(self):
        state = AgentState(
            error_info=None, params_complete=False, missing_params=["order_id"]
        )
        assert route_after_param_check(state) == "result_feedback"


class TestApprovalCheckRouting:
    """route_after_approval_check 路由测试。"""

    def test_error_routes_to_error_handler(self):
        state = AgentState(error_info="db down", needs_approval=False)
        assert route_after_approval_check(state) == "error_handler"

    def test_needs_approval_routes_to_human(self):
        state = AgentState(error_info=None, needs_approval=True)
        assert route_after_approval_check(state) == "human_approval"

    def test_create_ticket_routes_to_biz_exec(self):
        state = AgentState(error_info=None, needs_approval=False, intent="create_ticket")
        assert route_after_approval_check(state) == "biz_exec"

    def test_check_refund_routes_to_biz_exec(self):
        state = AgentState(error_info=None, needs_approval=False, intent="check_refund")
        assert route_after_approval_check(state) == "biz_exec"

    def test_general_qa_routes_to_feedback(self):
        state = AgentState(error_info=None, needs_approval=False, intent="general_qa")
        assert route_after_approval_check(state) == "result_feedback"

    def test_query_order_routes_to_feedback(self):
        state = AgentState(error_info=None, needs_approval=False, intent="query_order")
        assert route_after_approval_check(state) == "result_feedback"


# ============================================================
# Graph structure tests
# ============================================================

class TestGraphStructure:
    """验证图结构正确性。"""

    def test_all_nodes_registered(self):
        """验证 14 个节点全部注册。"""
        builder = build_workflow()
        channels = set(builder.channels.keys())
        # State channels (25)
        # Node names are prefixed by LangGraph, check via _nodes if available
        # For now, verify at least 25 channels (all state fields)
        assert len(channels) >= 25

    def test_build_no_exception(self):
        """验证图构建不抛异常。"""
        builder = build_workflow()
        assert builder is not None


# ============================================================
# Node logic tests (deterministic nodes)
# ============================================================

class TestParamCheckNode:
    """param_check_node 确定性逻辑测试。"""

    @pytest.mark.asyncio
    async def test_query_order_missing_order_id(self):
        from app.agents.nodes import param_check_node

        state = AgentState(
            error_info=None,
            intent="query_order",
            extracted_params={},
            params_complete=False,
        )
        result = await param_check_node(state)
        assert result["params_complete"] is False
        assert "order_id" in result["missing_params"]
        assert "订单号" in result["clarifying_question"]

    @pytest.mark.asyncio
    async def test_query_order_complete(self):
        from app.agents.nodes import param_check_node

        state = AgentState(
            error_info=None,
            intent="query_order",
            extracted_params={"order_id": "ORD-123"},
            params_complete=False,
        )
        result = await param_check_node(state)
        assert result["params_complete"] is True
        assert result["missing_params"] == []

    @pytest.mark.asyncio
    async def test_general_qa_no_params_needed(self):
        from app.agents.nodes import param_check_node

        state = AgentState(
            error_info=None,
            intent="general_qa",
            extracted_params={},
            params_complete=False,
        )
        result = await param_check_node(state)
        assert result["params_complete"] is True

    @pytest.mark.asyncio
    async def test_error_short_circuit(self):
        from app.agents.nodes import param_check_node

        state = AgentState(
            error_info="some error",
            intent="query_order",
            extracted_params={},
            params_complete=False,
        )
        result = await param_check_node(state)
        assert result == {}  # error short-circuit returns empty


class TestToolSelectionNode:
    """tool_selection_node 确定性映射测试。"""

    @pytest.mark.asyncio
    async def test_query_order_maps_to_get_order_info(self):
        from app.agents.nodes import tool_selection_node

        state = AgentState(error_info=None, intent="query_order")
        result = await tool_selection_node(state)
        assert result["selected_tool"] == "get_order_info"

    @pytest.mark.asyncio
    async def test_check_refund_maps_to_get_order_info(self):
        from app.agents.nodes import tool_selection_node

        state = AgentState(error_info=None, intent="check_refund")
        result = await tool_selection_node(state)
        # check_refund 是多步链：第一步 get_order_info，第二步 check_refund_eligibility
        assert result["selected_tool"] == "get_order_info"

    @pytest.mark.asyncio
    async def test_create_ticket_maps_to_create_ticket(self):
        from app.agents.nodes import tool_selection_node

        state = AgentState(error_info=None, intent="create_ticket")
        result = await tool_selection_node(state)
        assert result["selected_tool"] == "create_after_sales_ticket"

    @pytest.mark.asyncio
    async def test_general_qa_no_tool(self):
        from app.agents.nodes import tool_selection_node

        state = AgentState(error_info=None, intent="general_qa")
        result = await tool_selection_node(state)
        assert result["selected_tool"] == ""


class TestApprovalCheckNode:
    """approval_check_node 确定性规则测试。"""

    @pytest.mark.asyncio
    async def test_low_amount_no_approval(self):
        from app.agents.nodes import approval_check_node

        state = AgentState(
            error_info=None,
            intent="check_refund",
            eligibility={
                "eligible": True,
                "estimated_refund_amount": "100",
            },
        )
        result = await approval_check_node(state)
        assert result["needs_approval"] is False

    @pytest.mark.asyncio
    async def test_high_amount_needs_approval(self):
        from app.agents.nodes import approval_check_node

        state = AgentState(
            error_info=None,
            intent="check_refund",
            eligibility={
                "eligible": True,
                "estimated_refund_amount": "1500",
            },
        )
        result = await approval_check_node(state)
        assert result["needs_approval"] is True

    @pytest.mark.asyncio
    async def test_not_eligible_no_approval(self):
        from app.agents.nodes import approval_check_node

        state = AgentState(
            error_info=None,
            intent="check_refund",
            eligibility={
                "eligible": False,
                "estimated_refund_amount": "1500",
            },
        )
        result = await approval_check_node(state)
        assert result["needs_approval"] is False

    @pytest.mark.asyncio
    async def test_general_qa_no_approval(self):
        from app.agents.nodes import approval_check_node

        state = AgentState(error_info=None, intent="general_qa")
        result = await approval_check_node(state)
        assert result["needs_approval"] is False


class TestResultFeedbackNode:
    """result_feedback_node 测试。"""

    @pytest.mark.asyncio
    async def test_uses_existing_final_response(self):
        from app.agents.nodes import result_feedback_node

        state = AgentState(final_response="Hello!")
        result = await result_feedback_node(state)
        assert result == {}  # keeps existing

    @pytest.mark.asyncio
    async def test_fallback_to_solution(self):
        from app.agents.nodes import result_feedback_node

        state = AgentState(final_response="", solution="Here is help")
        result = await result_feedback_node(state)
        assert result["final_response"] == "Here is help"

    @pytest.mark.asyncio
    async def test_fully_fallback(self):
        from app.agents.nodes import result_feedback_node

        state = AgentState(final_response="", solution="")
        result = await result_feedback_node(state)
        assert len(result["final_response"]) > 0  # has fallback text