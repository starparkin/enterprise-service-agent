"""Agents — Agent 核心逻辑

第四阶段：
- llm: LLM 调用封装（chat / chat_with_tools）
- tools: 工具注册框架（ToolDefinition / ToolResult / ToolRegistry）
- tool_funcs: 10 个业务工具实现
- conversation: 多轮对话管理
- agent: Agent 工具调用循环（run_agent）
"""

# 确保 tool_funcs 模块的装饰器在工具注册表使用前执行
from app.agents import tool_funcs  # noqa: F401