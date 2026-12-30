"""
LLM wrapper manual verification script

Usage:
    cd backend
    $env:PYTHONPATH='.'
    .venv\\Scripts\\python.exe tests/manual_test_llm.py
"""

import asyncio

from app.agents.llm import chat, chat_with_tools


async def test_simple_chat():
    """Test 1: Simple chat"""
    print("=" * 60)
    print("Test 1: Simple chat()")
    print("=" * 60)

    resp = await chat(
        messages=[{"role": "user", "content": "Hello, introduce yourself in one sentence."}],
        temperature=0.1,
    )

    msg = resp.choices[0].message
    usage = resp.usage
    print(f"Reply: {msg.content}")
    print(f"Tokens: prompt={usage.prompt_tokens}, completion={usage.completion_tokens}, total={usage.total_tokens}")
    print()


async def test_tool_calling():
    """Test 2: Function Calling"""
    print("=" * 60)
    print("Test 2: Function Calling chat_with_tools()")
    print("=" * 60)

    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_order_info",
                "description": "Query order details by order number, including status, amount, items",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {
                            "type": "string",
                            "description": "Order number, e.g. ORD-20240101000000-ABC123",
                        }
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_order_list",
                "description": "Query current user's order list",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "status": {
                            "type": "string",
                            "enum": ["pending", "paid", "shipped", "delivered", "completed", "cancelled"],
                            "description": "Filter by order status",
                        },
                        "page": {"type": "integer", "description": "Page number"},
                    },
                },
            },
        },
    ]

    resp = await chat_with_tools(
        messages=[{"role": "user", "content": "Help me look up order ORD-20260001"}],
        tools=tools,
        temperature=0.1,
    )

    msg = resp.choices[0].message
    usage = resp.usage

    print(f"finish_reason: {resp.choices[0].finish_reason}")
    if msg.tool_calls:
        print(f"Tool calls ({len(msg.tool_calls)}):")
        for tc in msg.tool_calls:
            print(f"  - {tc.function.name}({tc.function.arguments})")
    else:
        print(f"Text reply: {msg.content}")

    print(f"Tokens: prompt={usage.prompt_tokens}, completion={usage.completion_tokens}, total={usage.total_tokens}")
    print()


async def test_multi_tool_calling():
    """Test 3: Model autonomously selects multiple tools"""
    print("=" * 60)
    print("Test 3: Multi-tool selection for ambiguous intent")
    print("=" * 60)

    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_order_info",
                "description": "Query a single order's detailed information by order number",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order number"},
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_logistics_info",
                "description": "Query logistics information by order number, including carrier, tracking number, status",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order number"},
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_product_info",
                "description": "Query product details by product ID or name, including price, category, return policy",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_id": {"type": "string", "description": "Product ID or SKU"},
                        "product_name": {"type": "string", "description": "Product name keyword"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "check_refund_eligibility",
                "description": "Check if an order qualifies for refund. Returns eligibility, reason, and refundable amount",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order number"},
                    },
                    "required": ["order_id"],
                },
            },
        },
    ]

    resp = await chat_with_tools(
        messages=[
            {
                "role": "user",
                "content": "My order ORD-20260001 arrived damaged. Can I get a refund?",
            }
        ],
        tools=tools,
        temperature=0.1,
    )

    msg = resp.choices[0].message
    usage = resp.usage

    print(f"finish_reason: {resp.choices[0].finish_reason}")
    if msg.tool_calls:
        print(f"Model selected {len(msg.tool_calls)} tool(s):")
        for tc in msg.tool_calls:
            print(f"  - {tc.function.name}({tc.function.arguments})")
    else:
        print(f"Text reply: {msg.content}")

    print(f"Tokens: prompt={usage.prompt_tokens}, completion={usage.completion_tokens}, total={usage.total_tokens}")
    print()


async def main():
    print()
    print(">>> DeepSeek LLM Wrapper Verification")
    print("Model: deepseek-chat")
    print()

    try:
        await test_simple_chat()
        await test_tool_calling()
        await test_multi_tool_calling()
        print("=== All tests completed! ===")
    except RuntimeError as e:
        print(f"\n*** Call failed: {e}")
        print("Please check:")
        print("  1. DEEPSEEK_API_KEY is set in .env file")
        print("  2. Network can reach api.deepseek.com")
        print("  3. API Key has sufficient balance")


if __name__ == "__main__":
    asyncio.run(main())