"""Agent 执行监控查询与聚合。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.core.exceptions import NotFoundException
from app.models.agent import AgentRun, ToolCall
from app.schemas.agent import (
    AgentRunListResponse,
    AgentRunResponse,
    CostsResponse,
    MonitoringStatsResponse,
    TodayStats,
    TokenUsageStats,
    ToolCallResponse,
    ToolStats,
    ToolUsageItem,
    TrajectoryResponse,
    TrajectoryStep,
)


def _duration_ms(start: datetime | None, finish: datetime | None) -> int | None:
    if start is None or finish is None:
        return None
    return max(0, round((finish - start).total_seconds() * 1000))


def _tool_call_response(call: ToolCall) -> ToolCallResponse:
    return ToolCallResponse(
        id=call.id,
        tool_name=call.tool_name,
        arguments=call.arguments,
        result=call.result,
        error_message=call.error_message,
        started_at=call.started_at,
        finished_at=call.finished_at,
        duration_ms=_duration_ms(call.started_at, call.finished_at),
    )


def _run_response(run: AgentRun) -> AgentRunResponse:
    info = run.input if isinstance(run.input, dict) else {}
    calls = sorted(
        run.tool_calls or [],
        key=lambda c: (c.started_at is None, c.started_at or datetime.min.replace(tzinfo=timezone.utc)),
    )
    return AgentRunResponse(
        id=run.id,
        ticket_id=run.ticket_id,
        conversation_id=info.get("conversation_id"),
        user_id=info.get("user_id"),
        message=info.get("message"),
        status=run.status,
        input=run.input,
        output=run.output,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=_duration_ms(run.started_at, run.finished_at),
        token_usage=run.token_usage,
        tool_calls=[_tool_call_response(c) for c in calls],
        created_at=run.created_at,
    )


async def list_runs(
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> AgentRunListResponse:
    async with AsyncSessionLocal() as db:
        base = select(AgentRun).where(AgentRun.is_deleted.is_(False))
        if status:
            base = base.where(AgentRun.status == status)
        if date_from is not None:
            base = base.where(AgentRun.started_at >= date_from)
        if date_to is not None:
            base = base.where(AgentRun.started_at <= date_to)
        total = (
            await db.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        result = await db.execute(
            base.options(selectinload(AgentRun.tool_calls))
            .order_by(AgentRun.started_at.desc().nullslast(), AgentRun.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [_run_response(run) for run in result.scalars().unique().all()]
        return AgentRunListResponse(
            items=items, total=total, page=page, page_size=page_size
        )


async def get_run(run_id: uuid.UUID) -> AgentRunResponse:
    async with AsyncSessionLocal() as db:
        # 显式按 start 排序装载工具调用，避免异步懒加载。
        run = (
            await db.execute(
                select(AgentRun)
                .where(AgentRun.id == run_id, AgentRun.is_deleted.is_(False))
                .options(selectinload(AgentRun.tool_calls))
            )
        ).scalar_one_or_none()
        if run is None:
            raise NotFoundException("Agent 执行记录不存在")
        return _run_response(run)


async def get_trajectory(run_id: uuid.UUID) -> TrajectoryResponse:
    run = await get_run(run_id)
    steps: list[TrajectoryStep] = []
    index = 1
    steps.append(
        TrajectoryStep(
            index=index,
            type="input",
            title="接收用户消息",
            detail=run.message,
            status="completed",
            timestamp=run.started_at,
        )
    )
    index += 1
    for call in run.tool_calls:
        success = bool((call.result or {}).get("success")) if isinstance(call.result, dict) else None
        call_status = "running" if call.finished_at is None else ("completed" if success else "failed")
        steps.append(
            TrajectoryStep(
                index=index,
                type="tool",
                title=call.tool_name,
                detail=call.error_message or "已执行工具并返回结果" if call.finished_at else "工具执行中",
                status=call_status,
                timestamp=call.started_at,
                duration_ms=call.duration_ms,
            )
        )
        index += 1
    if run.error_message:
        steps.append(
            TrajectoryStep(
                index=index,
                type="error",
                title="执行异常",
                detail=run.error_message,
                status="failed",
                timestamp=run.finished_at,
            )
        )
        index += 1
    if run.output:
        steps.append(
            TrajectoryStep(
                index=index,
                type="output",
                title="生成最终回复",
                detail=run.output,
                status=run.status,
                timestamp=run.finished_at,
                duration_ms=run.duration_ms,
            )
        )
    return TrajectoryResponse(
        agent_run_id=run.id, status=run.status, steps=steps
    )


async def _token_totals(db) -> tuple[int, int, int]:
    row = (
        await db.execute(
            select(
                func.coalesce(
                    func.sum(cast(AgentRun.token_usage["input_tokens"].astext, Integer)), 0
                ),
                func.coalesce(
                    func.sum(cast(AgentRun.token_usage["output_tokens"].astext, Integer)), 0
                ),
                func.coalesce(
                    func.sum(cast(AgentRun.token_usage["total_tokens"].astext, Integer)), 0
                ),
            ).where(AgentRun.is_deleted.is_(False))
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0), int(row[2] or 0)


async def get_stats() -> MonitoringStatsResponse:
    async with AsyncSessionLocal() as db:
        now_local = datetime.now().astimezone()
        start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        start_utc = start_local.astimezone(timezone.utc)
        today_rows = (
            await db.execute(
                select(AgentRun).where(
                    AgentRun.is_deleted.is_(False),
                    AgentRun.started_at >= start_utc,
                )
            )
        ).scalars().all()
        successful_statuses = {"completed", "pending_approval"}
        successful = sum(1 for r in today_rows if r.status in successful_statuses)
        failed = sum(1 for r in today_rows if r.status == "failed")
        interrupted = sum(1 for r in today_rows if r.status == "interrupted")
        running = sum(1 for r in today_rows if r.status == "running")
        total = len(today_rows)
        durations = [
            _duration_ms(r.started_at, r.finished_at)
            for r in today_rows
            if r.started_at is not None and r.finished_at is not None
        ]
        durations = [d for d in durations if d is not None]
        today = TodayStats(
            total_runs=total,
            successful_runs=successful,
            failed_runs=failed,
            interrupted_runs=interrupted,
            running_runs=running,
            success_rate=round(successful / total * 100, 2) if total else 0.0,
            avg_duration_ms=round(sum(durations) / len(durations)) if durations else 0,
        )

        input_tokens, output_tokens, total_tokens = await _token_totals(db)
        token_usage = TokenUsageStats(
            total_input_tokens=input_tokens,
            total_output_tokens=output_tokens,
            total_tokens=total_tokens,
            total_cost_usd=0.0,
        )

        tool_total = (
            await db.execute(
                select(func.count()).select_from(ToolCall).where(ToolCall.is_deleted.is_(False))
            )
        ).scalar_one()
        top_rows = (
            await db.execute(
                select(ToolCall.tool_name, func.count(ToolCall.id).label("count"))
                .where(ToolCall.is_deleted.is_(False))
                .group_by(ToolCall.tool_name)
                .order_by(func.count(ToolCall.id).desc(), ToolCall.tool_name.asc())
                .limit(5)
            )
        ).all()
        tool_stats = ToolStats(
            total=int(tool_total or 0),
            top_tools=[ToolUsageItem(name=name, count=int(count)) for name, count in top_rows],
        )
        return MonitoringStatsResponse(
            today=today, token_usage=token_usage, tool_calls=tool_stats
        )


async def get_costs() -> CostsResponse:
    async with AsyncSessionLocal() as db:
        input_tokens, output_tokens, total_tokens = await _token_totals(db)
        return CostsResponse(
            total_input_tokens=input_tokens,
            total_output_tokens=output_tokens,
            total_tokens=total_tokens,
            total_cost_usd=0.0,
            pricing_configured=False,
        )
