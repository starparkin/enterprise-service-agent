"""
工单 & 售后模型

字段对齐 docs/DATABASE.md §3.3 工单与售后。
这条链路是项目的核心：Ticket → RefundRequest → ApprovalTask
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, Numeric, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.order import Order
    from app.models.agent import AgentRun


class Ticket(BaseModel):
    """工单表 — 用户提交售后申请。"""

    __tablename__ = "tickets"

    ticket_no: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, comment="工单号"
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, comment="申请人"
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id"), comment="关联订单"
    )
    type: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="工单类型：refund/return/exchange/complaint"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="open", comment="工单状态"
    )
    priority: Mapped[str] = mapped_column(
        String(16), default="normal", comment="优先级"
    )
    reason: Mapped[str | None] = mapped_column(
        Text, comment="申请原因（简短）"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="详细描述"
    )
    evidence_urls: Mapped[dict | None] = mapped_column(
        JSONB, default=dict, comment="举证文件 JSON 数组"
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), comment="指派客服"
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="解决时间"
    )

    # ---- 关系 ----
    user: Mapped["User"] = relationship("User", back_populates="tickets", foreign_keys=[user_id])
    assignee: Mapped["User | None"] = relationship(
        "User", back_populates="assigned_tickets", foreign_keys=[assigned_to]
    )
    order: Mapped["Order | None"] = relationship("Order", back_populates="tickets")
    records: Mapped[list["TicketRecord"]] = relationship("TicketRecord", back_populates="ticket")
    refund_requests: Mapped[list["RefundRequest"]] = relationship("RefundRequest", back_populates="ticket")
    agent_runs: Mapped[list["AgentRun"]] = relationship("AgentRun", back_populates="ticket")

    def __repr__(self) -> str:
        return f"<Ticket(ticket_no={self.ticket_no!r}, status={self.status!r})>"


class TicketRecord(BaseModel):
    """工单操作记录 — 谁在什么时间做了什么操作。"""

    __tablename__ = "ticket_records"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tickets.id"), nullable=False, comment="所属工单"
    )
    operator_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, comment="操作人"
    )
    action: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="操作类型"
    )
    content: Mapped[str | None] = mapped_column(
        Text, comment="操作内容"
    )
    attachments: Mapped[dict | None] = mapped_column(
        JSONB, default=dict, comment="附件 JSON"
    )

    # ---- 关系 ----
    ticket: Mapped["Ticket"] = relationship("Ticket", back_populates="records")
    operator: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<TicketRecord(action={self.action!r})>"


class RefundRequest(BaseModel):
    """退款申请 — 一笔工单可以有多次退款请求。"""

    __tablename__ = "refund_requests"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tickets.id"), nullable=False, comment="所属工单"
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="退款金额"
    )
    reason: Mapped[str | None] = mapped_column(
        String(256), comment="退款原因"
    )
    evidence: Mapped[dict | None] = mapped_column(
        JSONB, default=dict, comment="退款凭证"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", comment="审批状态"
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, comment="幂等键"
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), comment="审核人"
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="审核时间"
    )

    # ---- 关系 ----
    ticket: Mapped["Ticket"] = relationship("Ticket", back_populates="refund_requests")
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewed_by])
    approval_task: Mapped["ApprovalTask | None"] = relationship("ApprovalTask", back_populates="refund_request", uselist=False)

    def __repr__(self) -> str:
        return f"<RefundRequest(amount={self.amount!r}, status={self.status!r})>"


class ApprovalTask(BaseModel):
    """审批任务 — 退款申请需要特定审批人通过。"""

    __tablename__ = "approval_tasks"

    refund_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("refund_requests.id"), nullable=False, comment="关联退款申请"
    )
    approver_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, comment="审批人"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", comment="审批状态"
    )
    comment: Mapped[str | None] = mapped_column(
        Text, comment="审批意见"
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="审批时间"
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="审批超时时间"
    )

    # ---- 关系 ----
    refund_request: Mapped["RefundRequest"] = relationship("RefundRequest", back_populates="approval_task")
    approver: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<ApprovalTask(status={self.status!r})>"