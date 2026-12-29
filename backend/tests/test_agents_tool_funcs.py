"""
Agent 业务工具测试（任务 4.3）

覆盖:
- 所有 10 个工具注册正确
- JSON Schema 参数定义完整
- 工具函数签名与 Schema 一致
- 参数缺失时返回友好错误
"""

import pytest

# 导入会触发 @registry.decorator 注册所有工具
import app.agents.tool_funcs  # noqa: F401
from app.agents.tools import registry


# ============================================================
# 注册验证
# ============================================================

EXPECTED_TOOLS = [
    "check_refund_eligibility",
    "create_after_sales_ticket",
    "get_logistics_info",
    "get_order_info",
    "get_order_list",
    "get_product_info",
    "get_refund_status",
    "get_ticket_status",
    "search_after_sales_policy",
    "submit_refund_request",
]


class TestToolRegistration:
    def test_all_10_tools_registered(self):
        names = registry.list_names()
        for name in EXPECTED_TOOLS:
            assert name in names, f"工具 '{name}' 未注册"

    def test_no_extra_tools(self):
        assert len(registry.list_names()) == 10

    def test_each_tool_has_openai_schema(self):
        schemas = registry.get_openai_schemas()
        assert len(schemas) == 10
        for s in schemas:
            assert s["type"] == "function"
            assert "name" in s["function"]
            assert "description" in s["function"]
            assert "parameters" in s["function"]
            assert len(s["function"]["description"]) > 10, (
                f"工具 {s['function']['name']} 描述过短"
            )

    def test_each_required_tool_has_required_params(self):
        """需要必填参数的工具，Schema 中应声明 required。"""
        tools_with_required = {
            "get_order_info": ["order_id"],
            "get_logistics_info": ["order_id"],
            "check_refund_eligibility": ["order_id"],
            "create_after_sales_ticket": ["ticket_type", "reason"],
            "submit_refund_request": ["ticket_id", "reason"],
            "get_ticket_status": ["ticket_id"],
            "get_refund_status": ["refund_id"],
        }
        for name, expected in tools_with_required.items():
            tool = registry.get(name)
            assert tool is not None
            required = tool.parameters.get("required", [])
            for param in expected:
                assert param in required, f"工具 {name} 缺少必填参数 {param}"


# ============================================================
# Schema 参数一致性
# ============================================================


class TestToolSchemas:
    def test_get_order_list_has_enum_status(self):
        tool = registry.get("get_order_list")
        props = tool.parameters["properties"]
        assert "enum" in props["status"]
        assert "pending" in props["status"]["enum"]

    def test_create_after_sales_ticket_has_enum_type(self):
        tool = registry.get("create_after_sales_ticket")
        props = tool.parameters["properties"]
        assert "enum" in props["ticket_type"]
        assert "refund" in props["ticket_type"]["enum"]

    def test_search_policy_has_no_required(self):
        tool = registry.get("search_after_sales_policy")
        assert "required" not in tool.parameters

    def test_get_product_info_has_no_required(self):
        tool = registry.get("get_product_info")
        assert "required" not in tool.parameters


# ============================================================
# 函数签名匹配
# ============================================================


class TestToolSignatures:
    def test_get_order_info_accepts_order_id(self):
        import inspect
        tool = registry.get("get_order_info")
        sig = inspect.signature(tool.func)
        assert "order_id" in sig.parameters

    def test_create_ticket_accepts_user_id(self):
        import inspect
        tool = registry.get("create_after_sales_ticket")
        sig = inspect.signature(tool.func)
        assert "user_id" in sig.parameters

    def test_submit_refund_accepts_user_id(self):
        import inspect
        tool = registry.get("submit_refund_request")
        sig = inspect.signature(tool.func)
        assert "user_id" in sig.parameters

    def test_get_order_list_accepts_user_id(self):
        import inspect
        tool = registry.get("get_order_list")
        sig = inspect.signature(tool.func)
        assert "user_id" in sig.parameters


# ============================================================
# 参数缺失处理
# ============================================================


class TestToolMissingParams:
    @pytest.mark.asyncio
    async def test_get_product_info_no_params(self):
        result = await registry.execute("get_product_info")
        assert result.success is False
        assert "商品 ID 或商品名称" in result.error

    @pytest.mark.asyncio
    async def test_create_ticket_no_reason(self):
        """缺少 reason 应该报错（TypeError/参数缺失）"""
        # 需要 user_id 但不传 reason
        result = await registry.execute(
            "create_after_sales_ticket",
            user_id="00000000-0000-0000-0000-000000000001",
            ticket_type="refund",
        )
        # 可能是类型错误或成功（reason 作为可选），取决于实现
        # 当前工具中 reason 是 required，所以会报类型错误
        assert not result.success

    @pytest.mark.asyncio
    async def test_get_order_info_no_params(self):
        result = await registry.execute("get_order_info")
        assert result.success is False