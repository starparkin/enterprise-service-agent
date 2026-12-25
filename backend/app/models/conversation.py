"""
会话 & 消息模型

字段对齐 docs/DATABASE.md §3.4 会话管理。
用户与 AI 客服的对话记录。
"""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User


class Conversation(BaseModel):
    """会话 — 用户和 AI 之间的一次完整对话。"""

    __tablename__ = "conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, comment="所属用户"
    )
    title: Mapped[str | None] = mapped_column(
        String(256), comment="会话标题（可由首条消息自动生成）"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="active", comment="状态：active / closed"
    )

    # ---- 关系 ----
    user: Mapped["User"] = relationship("User", back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship("Message", back_populates="conversation")

    def __repr__(self) -> str:
        return f"<Conversation(title={self.title!r}, status={self.status!r})>"


class Message(BaseModel):
    """消息 — 对话中的一条记录（user / assistant / system / tool）。"""

    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id"), nullable=False, comment="所属会话"
    )
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="角色：user / assistant / system / tool"
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="消息内容"
    )
    token_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="Token 数量（用于统计和计费）"
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSONB, default=dict, comment="扩展元数据"
    )

    # ---- 关系 ----
    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")

    def __repr__(self) -> str:
        n = min(len(self.content), 30) if self.content else 0
        return f"<Message(role={self.role!r}, content={self.content[:n]!r}...)>"