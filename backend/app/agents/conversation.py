"""
多轮对话管理

职责：
- 按会话 ID 存储消息历史
- 支持按 token 估算裁剪旧消息
- 当前阶段使用内存存储，后续可迁移至 Redis / DB

设计原则：
- 轻量：不引入额外依赖，纯 Python dict
- 可替换：接口简单，后续切换存储无需改 agent 层
"""

from __future__ import annotations

from typing import Any


class ConversationManager:
    """会话管理 —— 按 conversation_id 存储消息列表。

    当前使用内存 dict，重启后丢失。适合开发阶段。
    """

    def __init__(self, max_messages: int = 50) -> None:
        self._store: dict[str, list[dict[str, Any]]] = {}
        self._max_messages = max_messages

    def add(self, conversation_id: str, role: str, content: str | None,
            tool_calls: list[dict] | None = None,
            tool_call_id: str | None = None,
            name: str | None = None) -> None:
        """添加一条消息到会话历史。"""
        if conversation_id not in self._store:
            self._store[conversation_id] = []

        msg: dict[str, Any] = {"role": role}

        if content is not None:
            msg["content"] = content
        if tool_calls:
            msg["tool_calls"] = tool_calls
        if tool_call_id:
            msg["tool_call_id"] = tool_call_id
        if name:
            msg["name"] = name

        self._store[conversation_id].append(msg)

        # 裁剪
        if len(self._store[conversation_id]) > self._max_messages:
            self._store[conversation_id] = self._store[conversation_id][-self._max_messages:]

    def get_history(self, conversation_id: str) -> list[dict[str, Any]]:
        """获取会话的完整消息历史（副本）。"""
        return list(self._store.get(conversation_id, []))

    def clear(self, conversation_id: str) -> None:
        """清空会话历史。"""
        self._store.pop(conversation_id, None)

    def estimate_tokens(self, messages: list[dict[str, Any]]) -> int:
        """粗略估算消息列表的 token 数（中文按 2 字符≈1 token）。"""
        total = 0
        for msg in messages:
            for key in ("content", "name"):
                val = msg.get(key)
                if isinstance(val, str):
                    total += max(1, len(val) // 2)
            for tc in msg.get("tool_calls", []):
                func = tc.get("function", {})
                arguments = func.get("arguments", "")
                total += max(1, len(arguments) // 2)
        return total

    def trim_to_fit(self, messages: list[dict[str, Any]], max_tokens: int = 8000) -> list[dict[str, Any]]:
        """从最早的消息开始裁剪，保留最近的消息不超过 max_tokens。"""
        while self.estimate_tokens(messages) > max_tokens and len(messages) > 2:
            messages = messages[2:]  # 每次跳一对（user + assistant）
        return messages


# 全局会话管理器
conversations = ConversationManager()