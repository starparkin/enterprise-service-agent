"""
评估模型

字段对齐 docs/DATABASE.md §3.7 评估体系。
用于离线评测 Agent 的服务质量（准确率、响应时间等）。
"""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, Boolean, Numeric, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.agent import AgentRun


class EvaluationCase(BaseModel):
    """评估用例 — 一个标准测试场景。"""

    __tablename__ = "evaluation_cases"

    title: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="用例标题"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="用例描述"
    )
    scenario: Mapped[dict] = mapped_column(
        JSONB, nullable=False, comment="测试场景（用户输入、上下文等）"
    )
    expected_actions: Mapped[dict | None] = mapped_column(
        JSONB, comment="预期 Agent 应执行的操作"
    )
    expected_output: Mapped[str | None] = mapped_column(
        Text, comment="期望输出"
    )
    difficulty: Mapped[str] = mapped_column(
        String(16), default="medium", comment="难度：easy / medium / hard"
    )
    tags: Mapped[dict | None] = mapped_column(
        JSONB, default=dict, comment="标签"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否启用"
    )

    # ---- 关系 ----
    results: Mapped[list["EvaluationResult"]] = relationship("EvaluationResult", back_populates="case")

    def __repr__(self) -> str:
        return f"<EvaluationCase(title={self.title!r})>"


class EvaluationResult(BaseModel):
    """评估结果 — 一次 Agent Run 在一个测试用例上的评测结果。"""

    __tablename__ = "evaluation_results"

    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluation_cases.id"), nullable=False, comment="所属用例"
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id"), comment="被评测的 Agent Run"
    )
    passed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="是否通过"
    )
    score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2), comment="评分（0-100）"
    )
    metrics: Mapped[dict | None] = mapped_column(
        JSONB, comment="详细指标（准确率、响应时间等）"
    )
    actual_output: Mapped[str | None] = mapped_column(
        Text, comment="Agent 实际输出"
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, comment="错误信息"
    )
    run_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, comment="第几次运行"
    )

    # ---- 关系 ----
    case: Mapped["EvaluationCase"] = relationship("EvaluationCase", back_populates="results")
    agent_run: Mapped["AgentRun | None"] = relationship("AgentRun", back_populates="evaluation_results")

    def __repr__(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return f"<EvaluationResult({status}, score={self.score!r})>"