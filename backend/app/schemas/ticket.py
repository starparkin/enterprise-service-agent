"""
工单 & 售后 Pydantic Schema

对应 docs/DATABASE.md §3.4 工单与售后。
涵盖：Ticket、TicketRecord、RefundRequest、ApprovalTask
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


# ============================================================
# 枚举
# ============================================================

class TicketType(str, Enum):
    refund = "refund"
    return_goods = "return"
    exchange = "exchange"
    complaint = "complaint"
    inquiry = "inquiry"


class TicketStatus(str, Enum):
    pending = "pending"
    agent_processing = "agent_processing"
    awaiting_info = "awaiting_info"
    pending_approval = "pending_approval"
    manual_processing = "manual_processing"
    completed = "completed"
    rejected = "rejected"
    failed = "failed"


class TicketPriority(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"
    urgent = "urgent"


class RefundStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    executed = "executed"
    failed = "failed"


class ApprovalStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"


# ============================================================
# 工单创建 & 查询
# ============================================================

class TicketCreateRequest(BaseModel):
    """客户创建工单。"""
    order_id: uuid.UUID | None = Field(None, description="关联订单 ID")
    type: TicketType = Field(..., description="工单类型：refund/return/exchange/complaint/inquiry")
    reason: str = Field(..., min_length=2, max_length=256, description="事由（简短标题）")
    description: str | None = Field(None, max_length=2000, description="详细描述")


class TicketRecordResponse(BaseModel):
    """工单处理记录（只读）。"""
    id: uuid.UUID
    action: str
    content: str | None
    operator_name: str | None
    created_at: datetime


class TicketResponse(BaseModel):
    """工单详情（客户/admin 共享）。"""
    id: uuid.UUID
    ticket_no: str
    type: TicketType
    status: TicketStatus
    priority: TicketPriority
    reason: str | None
    description: str | None
    order_id: uuid.UUID | None
    assigned_to: uuid.UUID | None
    assignee_name: str | None
    username: str | None
    resolved_at: datetime | None
    records: list[TicketRecordResponse] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TicketListResponse(BaseModel):
    """工单列表（分页）。"""
    items: list[TicketResponse]
    total: int
    page: int
    page_size: int


# ============================================================
# 退款申请
# ============================================================

class RefundRequestCreate(BaseModel):
    """创建退款申请（与工单绑定）。"""
    amount: Decimal = Field(..., gt=0, description="退款金额")
    reason: str | None = Field(None, max_length=500, description="退款原因")
    idempotency_key: str | None = Field(None, max_length=64, description="幂等键，相同 key 不重复创建")


class RefundRequestResponse(BaseModel):
    """退款申请详情。"""
    id: uuid.UUID
    ticket_id: uuid.UUID
    amount: Decimal
    reason: str | None
    status: RefundStatus
    idempotency_key: str
    reviewed_by: uuid.UUID | None
    reviewer_name: str | None
    reviewed_at: datetime | None
    executed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================================
# 审批任务
# ============================================================

class ApprovalReviewRequest(BaseModel):
    """审批操作（通过/驳回）。"""
    action: str = Field(..., pattern="^(approved|rejected)$", description="审批动作")
    comment: str | None = Field(None, max_length=500, description="审批意见")


class ApprovalTaskResponse(BaseModel):
    """审批任务详情。"""
    id: uuid.UUID
    refund_request_id: uuid.UUID
    approver_id: uuid.UUID | None
    approver_name: str | None
    status: ApprovalStatus
    comment: str | None
    decided_at: datetime | None
    expires_at: datetime | None = Field(None, description="审批超时时间")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ApprovalTaskListResponse(BaseModel):
    """审批任务列表（分页）。"""
    items: list[ApprovalTaskResponse]
    total: int
    page: int
    page_size: int


# ============================================================
# 工单状态流转
# ============================================================

class TicketStatusUpdateRequest(BaseModel):
    """修改工单状态。"""
    action: str = Field(..., description="操作类型：assign / process / reject / complete")
    assigned_to: uuid.UUID | None = Field(None, description="指派人（action=assign 时必填）")
    comment: str | None = Field(None, max_length=500, description="操作备注")


class TicketAssignRequest(BaseModel):
    """分配工单给客服。"""
    agent_id: uuid.UUID = Field(..., description="客服 agent 的用户 ID")