"""
工具注册框架单元测试

测试覆盖：
- ToolResult 构造和 to_message()
- ToolDefinition 和 to_openai_schema()
- ToolRegistry 注册 / 查询 / 覆盖 / 执行 / 异常处理
"""

import pytest

from app.agents.tools import (
    ToolDefinition,
    ToolRegistry,
    ToolResult,
)


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def registry() -> ToolRegistry:
    """每次都新建一个空注册表。"""
    return ToolRegistry()


@pytest.fixture
def sample_tool() -> ToolDefinition:
    """一个标准工具定义。"""

    async def get_order(order_id: str) -> ToolResult:
        if order_id == "NOT_FOUND":
            return ToolResult(success=False, error="订单不存在")
        return ToolResult(
            success=True,
            data={"order_id": order_id, "status": "paid", "amount": 99.00},
        )

    return ToolDefinition(
        name="get_order_info",
        description="根据订单号查询订单详细信息",
        parameters={
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "订单号",
                }
            },
            "required": ["order_id"],
        },
        func=get_order,
    )


# ============================================================
# ToolResult
# ============================================================


class TestToolResult:
    def test_success_with_data(self):
        result = ToolResult(success=True, data={"key": "value"})
        assert result.success is True
        assert result.data == {"key": "value"}
        assert result.error is None

    def test_failure_with_error(self):
        result = ToolResult(success=False, error="something went wrong")
        assert result.success is False
        assert result.data is None
        assert result.error == "something went wrong"

    def test_to_message_success(self):
        result = ToolResult(success=True, data={"status": "ok"})
        msg = result.to_message()
        assert '"status"' in msg

    def test_to_message_failure(self):
        result = ToolResult(success=False, error="超时")
        msg = result.to_message()
        assert "超时" in msg


# ============================================================
# ToolDefinition
# ============================================================


class TestToolDefinition:
    def test_to_openai_schema(self, sample_tool):
        schema = sample_tool.to_openai_schema()
        assert schema["type"] == "function"
        assert schema["function"]["name"] == "get_order_info"
        assert schema["function"]["description"] == "根据订单号查询订单详细信息"
        assert schema["function"]["parameters"]["type"] == "object"
        assert "order_id" in schema["function"]["parameters"]["properties"]


# ============================================================
# ToolRegistry — 注册
# ============================================================


class TestToolRegistryRegister:
    def test_register_adds_tool(self, registry, sample_tool):
        registry.register(sample_tool)
        assert "get_order_info" in registry.list_names()

    def test_register_overwrite_warns(self, registry, sample_tool):
        registry.register(sample_tool)
        last = registry.register(sample_tool)  # 同名注册
        assert last is sample_tool
        assert len(registry.list_names()) == 1

    def test_decorator_registers_function(self, registry):
        @registry.decorator(
            name="echo",
            description="Echo back the input",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        )
        async def echo(text: str) -> ToolResult:
            return ToolResult(success=True, data={"echo": text})

        assert "echo" in registry.list_names()
        tool = registry.get("echo")
        assert tool is not None
        assert tool.name == "echo"
        assert tool.description == "Echo back the input"


# ============================================================
# ToolRegistry — 查询
# ============================================================


class TestToolRegistryQuery:
    def test_get_existing_tool(self, registry, sample_tool):
        registry.register(sample_tool)
        tool = registry.get("get_order_info")
        assert tool is sample_tool

    def test_get_missing_tool_returns_none(self, registry):
        tool = registry.get("nonexistent")
        assert tool is None

    def test_list_names_empty(self, registry):
        assert registry.list_names() == []

    @pytest.mark.asyncio
    async def test_list_names_sorted(self, registry):
        async def dummy(**kwargs) -> ToolResult:
            return ToolResult(success=True, data={})

        t1 = ToolDefinition(
            name="c_tool", description="", parameters={"type": "object", "properties": {}},
            func=dummy,
        )
        t2 = ToolDefinition(
            name="a_tool", description="", parameters={"type": "object", "properties": {}},
            func=dummy,
        )
        registry.register(t1)
        registry.register(t2)
        assert registry.list_names() == ["a_tool", "c_tool"]


# ============================================================
# ToolRegistry — Schema
# ============================================================


class TestToolRegistrySchema:
    def test_get_openai_schemas_empty(self, registry):
        schemas = registry.get_openai_schemas()
        assert schemas == []

    def test_get_openai_schemas_with_tools(self, registry, sample_tool):
        registry.register(sample_tool)
        schemas = registry.get_openai_schemas()
        assert len(schemas) == 1
        assert schemas[0]["type"] == "function"


# ============================================================
# ToolRegistry — 执行
# ============================================================


class TestToolRegistryExecute:
    @pytest.mark.asyncio
    async def test_execute_unknown_tool(self, registry):
        result = await registry.execute("ghost")
        assert result.success is False
        assert "未知工具" in result.error

    @pytest.mark.asyncio
    async def test_execute_success(self, registry, sample_tool):
        registry.register(sample_tool)
        result = await registry.execute("get_order_info", order_id="ORD-001")
        assert result.success is True
        assert result.data["status"] == "paid"

    @pytest.mark.asyncio
    async def test_execute_tool_not_found_error(self, registry, sample_tool):
        registry.register(sample_tool)
        result = await registry.execute("get_order_info", order_id="NOT_FOUND")
        assert result.success is False
        assert "订单不存在" in result.error

    @pytest.mark.asyncio
    async def test_execute_tool_raises_exception(self, registry):
        async def buggy(**kwargs) -> ToolResult:
            raise RuntimeError("boom")

        registry.register(
            ToolDefinition(
                name="buggy_tool",
                description="A buggy tool",
                parameters={"type": "object", "properties": {}},
                func=buggy,
            )
        )
        result = await registry.execute("buggy_tool")
        assert result.success is False
        assert "执行异常" in result.error

    @pytest.mark.asyncio
    async def test_execute_wrong_return_type(self, registry):
        async def returns_str(**kwargs) -> str:  # type: ignore[return-type]
            return "not a ToolResult"

        registry.register(
            ToolDefinition(
                name="bad_tool",
                description="Returns wrong type",
                parameters={"type": "object", "properties": {}},
                func=returns_str,  # type: ignore[arg-type]
            )
        )
        result = await registry.execute("bad_tool")
        assert result.success is False
        assert "返回类型错误" in result.error