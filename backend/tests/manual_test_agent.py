"""
Agent 集成测试 — 端到端验证 Agent 循环

Usage:
    cd backend
    $env:PYTHONPATH='.'
    .venv\\Scripts\\python.exe tests/manual_test_agent.py

Prerequisites:
    - DEEPSEEK_API_KEY in .env is valid
    - Database has some test data (at minimum a few orders)
"""

import asyncio
import sys

# 导入触发工具注册
import app.agents.tool_funcs  # noqa: F401
from app.agents.agent import run_agent

# Windows 控制台 UTF-8 支持
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


async def test_order_lookup():
    """Test: User asks about a specific order"""
    print("=" * 60)
    print("Test 1: Order lookup")
    print("=" * 60)
    resp = await run_agent(
        user_message="帮我查一下订单 ORD-20260001 的详细信息",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    print(f"Reply: {resp.message}")
    print(f"Tools called: {resp.tool_calls_made}")
    print(f"Iterations: {resp.iterations}")
    print()


async def test_refund_inquiry():
    """Test: User asks about refund eligibility"""
    print("=" * 60)
    print("Test 2: Refund eligibility check")
    print("=" * 60)
    resp = await run_agent(
        user_message="我的订单 ORD-20260001 收到了但是坏了，能退款吗？",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    print(f"Reply: {resp.message}")
    print(f"Tools called: {resp.tool_calls_made}")
    print(f"Iterations: {resp.iterations}")
    print()


async def test_policy_search():
    """Test: User asks about return policy"""
    print("=" * 60)
    print("Test 3: Policy search")
    print("=" * 60)
    resp = await run_agent(
        user_message="电子产品能退货吗？退货政策是什么？",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    print(f"Reply: {resp.message}")
    print(f"Tools called: {resp.tool_calls_made}")
    print(f"Iterations: {resp.iterations}")
    print()


async def test_multi_turn():
    """Test: Multi-turn conversation context"""
    print("=" * 60)
    print("Test 4: Multi-turn conversation")
    print("=" * 60)

    conv_id = None
    resp = await run_agent(
        user_message="帮我查一下订单 ORD-20260001",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    conv_id = resp.conversation_id
    print(f"[Turn 1] Reply: {resp.message}")
    print(f"[Turn 1] Tools: {resp.tool_calls_made}")
    print()

    resp = await run_agent(
        user_message="这个订单能退款吗？",
        user_id="00000000-0000-0000-0000-000000000001",
        conversation_id=conv_id,
    )
    print(f"[Turn 2] Reply: {resp.message}")
    print(f"[Turn 2] Tools: {resp.tool_calls_made}")
    print(f"Iterations: {resp.iterations}")
    print()


async def main():
    print()
    print(">>> Agent Integration Test")
    print("Model: qwen-plus (DashScope)")
    print("NOTE: Database must have test data for meaningful results")
    print()

    try:
        await test_order_lookup()
        await test_refund_inquiry()
        await test_policy_search()
        await test_multi_turn()
        print("=== All integration tests completed! ===")
    except RuntimeError as e:
        print(f"\n*** Failed: {e}")


if __name__ == "__main__":
    asyncio.run(main())