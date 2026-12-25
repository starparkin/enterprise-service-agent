"""
用户模型

字段对齐 docs/DATABASE.md §3.1 users 表。
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.ticket import Ticket, TicketRecord, RefundRequest, ApprovalTask
    from app.models.conversation import Conversation
    from app.models.agent import AgentRun


class User(BaseModel):
    """用户表 — 所有角色的统一入口（customer / agent / approver / admin）。"""

    __tablename__ = "users"

    username: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, comment="用户名"
    )
    email: Mapped[str | None] = mapped_column(
        String(128), unique=True, comment="邮箱"
    )
    hashed_password: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="密码哈希（bcrypt）"
    )
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="customer", comment="角色"
    )
    display_name: Mapped[str | None] = mapped_column(
        String(64), comment="显示名称"
    )
    phone: Mapped[str | None] = mapped_column(
        String(20), comment="手机号"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否启用"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="最后登录时间"
    )

    # ---- 关系 ----
    orders: Mapped[list["Order"]] = relationship("Order", back_populates="user")
    tickets: Mapped[list["Ticket"]] = relationship(
        "Ticket", back_populates="user", foreign_keys="Ticket.user_id"
    )
    assigned_tickets: Mapped[list["Ticket"]] = relationship(
        "Ticket", back_populates="assignee", foreign_keys="Ticket.assigned_to"
    )
    conversations: Mapped[list["Conversation"]] = relationship("Conversation", back_populates="user")

    def __repr__(self) -> str:
        return f"<User(username={self.username!r}, role={self.role!r})>"