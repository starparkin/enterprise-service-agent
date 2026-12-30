"""
工单 & 售后 API 路由

覆盖 docs/DATABASE.md §3.4 工单与售后：
- 工单 CRUD（创建/查看/列表/状态流转）
- 退款申请
- 审批处理
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.ticket import (
    ApprovalReviewRequest,
    ApprovalTaskListResponse,
    ApprovalTaskResponse,
    RefundRequestCreate,
    RefundRequestResponse,
    TicketAssignRequest,
    TicketCreateRequest,
    TicketListResponse,
    TicketResponse,
    TicketStatusUpdateRequest,
)
from app.services import ticket as ticket_service

router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])
refund_router = APIRouter(prefix="/api/v1/refunds", tags=["refunds"])
approval_router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])


# ============================================================
# 工单
# ============================================================

@router.post("", status_code=201, response_model=TicketResponse)
async def create_ticket(
    data: TicketCreateRequest,
    user: User = Depends(get_current_user),
):
    """客户创建工单。"""
    return await ticket_service.create_ticket(user.id, data)


@router.get("", response_model=TicketListResponse)
async def list_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    type: str | None = Query(None, alias="type"),
    user: User = Depends(get_current_user),
):
    """工单列表。"""
    return await ticket_service.list_tickets(
        user,
        page=page,
        page_size=page_size,
        status=status,
        type_=type,
    )


@router.get("/{ticket_id}", response_model=TicketResponse)
async def get_ticket(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_user),
):
    """工单详情。"""
    return await ticket_service.get_ticket(user, ticket_id)


@router.patch("/{ticket_id}/status", response_model=TicketResponse)
async def update_ticket_status(
    ticket_id: uuid.UUID,
    data: TicketStatusUpdateRequest,
    user: User = Depends(get_current_user),
):
    """处理工单（agent/admin）。状态流转。"""
    return await ticket_service.update_ticket_status(user, ticket_id, data)


# ============================================================
# 退款
# ============================================================

@router.post("/{ticket_id}/refund", status_code=201, response_model=RefundRequestResponse)
async def create_refund(
    ticket_id: uuid.UUID,
    data: RefundRequestCreate,
    user: User = Depends(get_current_user),
):
    """为客户工单申请退款。"""
    return await ticket_service.create_refund_request(user, ticket_id, data)


# ============================================================
# 审批
# ============================================================

@approval_router.get("", response_model=ApprovalTaskListResponse)
async def list_approvals(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, description="审批状态: pending/approved/rejected/expired"),
    user: User = Depends(get_current_user),
):
    """审批任务列表（分页 + 状态筛选）。"""
    result = await ticket_service.list_approvals(
        user,
        page=page,
        page_size=page_size,
        status=status,
    )
    return result


@approval_router.patch("/{approval_id}/review", response_model=ApprovalTaskResponse)
async def review_approval(
    approval_id: uuid.UUID,
    data: ApprovalReviewRequest,
    user: User = Depends(get_current_user),
):
    """审批人处理退款审批（通过/驳回）。"""
    return await ticket_service.review_approval(user, approval_id, data)