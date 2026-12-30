"""Agent 执行监控 API。"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user
from app.core.exceptions import ForbiddenException
from app.models.user import User
from app.schemas.agent import (
    AgentRunListResponse,
    AgentRunResponse,
    CostsResponse,
    MonitoringStatsResponse,
    TrajectoryResponse,
)
from app.services import monitoring as monitoring_service

router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])


def _require_monitor(user: User) -> None:
    if user.role not in ("agent", "admin"):
        raise ForbiddenException("仅客服专员与管理员可访问 Agent 执行监控")


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise ForbiddenException("仅管理员可访问成本统计")


@router.get("/runs", response_model=AgentRunListResponse)
async def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    user: User = Depends(get_current_user),
):
    _require_monitor(user)
    return await monitoring_service.list_runs(
        page=page,
        page_size=page_size,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
async def get_run(run_id: uuid.UUID, user: User = Depends(get_current_user)):
    _require_monitor(user)
    return await monitoring_service.get_run(run_id)


@router.get("/runs/{run_id}/trajectory", response_model=TrajectoryResponse)
async def get_trajectory(run_id: uuid.UUID, user: User = Depends(get_current_user)):
    _require_monitor(user)
    return await monitoring_service.get_trajectory(run_id)


@router.get("/stats", response_model=MonitoringStatsResponse)
async def get_stats(user: User = Depends(get_current_user)):
    _require_monitor(user)
    return await monitoring_service.get_stats()


@router.get("/costs", response_model=CostsResponse)
async def get_costs(user: User = Depends(get_current_user)):
    _require_admin(user)
    return await monitoring_service.get_costs()
