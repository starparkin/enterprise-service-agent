"""
Agent 执行模型

字段对齐 docs/DATABASE.md §3.6 Agent 执行记录。
记录每次 Agent 运行及其工具调用详情。
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, ForeignKey, DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.ticket import Ticket


class AgentRun(BaseModel):
    """Agent 执行记录 — 一次 Agent 处理一张工单为一个 run。"""

    __tablename__ = "agent_runs"

    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id"), comment="关联工单"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", comment="执行状态"
    )
    input: Mapped[dict | None] = mapped_column(
        JSONB, comment="输入参数"
    )
    output: Mapped[str | None] = mapped_column(
        Text, comment="执行结果"
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, comment="错误信息"
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="开始时间"
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="结束时间"
    )
    token_usage: Mapped[dict | None] = mapped_column(
        JSONB, comment="Token 用量统计"
    )

    # ---- 关系 ----
    ticket: Mapped["Ticket | None"] = relationship("Ticket", back_populates="agent_runs")
    tool_calls: Mapped[list["ToolCall"]] = relationship("ToolCall", back_populates="agent_run")
    evaluation_results: Mapped[list["EvaluationResult"]] = relationship(
        "EvaluationResult", back_populates="agent_run"
    )

    def __repr__(self) -> str:
        return f"<AgentRun(status={self.status!r})>"


class ToolCall(BaseModel):
    """工具调用日志 — Agent 每调用一个工具记录一条。"""

    __tablename__ = "tool_calls"

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_runs.id"), nullable=False, comment="所属 Agent Run"
    )
    tool_name: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="工具名称"
    )
    arguments: Mapped[dict | None] = mapped_column(
        JSONB, comment="调用参数"
    )
    result: Mapped[dict | None] = mapped_column(
        JSONB, comment="返回结果"
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, comment="错误信息"
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="开始时间"
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="结束时间"
    )

    # ---- 关系 ----
    agent_run: Mapped["AgentRun"] = relationship("AgentRun", back_populates="tool_calls")

    def __repr__(self) -> str:
        return f"<ToolCall(tool_name={self.tool_name!r})>"