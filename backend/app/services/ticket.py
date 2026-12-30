"""
售后 & 工单 Service

覆盖 docs/DATABASE.md §3.4 工单与售后完整业务：
- 工单创建/查看/列表
- 工单流转（assign / process / reject / complete）
- 退款申请 + 审批

每个方法自行管理数据库 session（不依赖 FastAPI Depends 的嵌套 context），
便于在 cli / agent / 定时任务中无侵入调用。
"""

from __future__ import annotations

import random
import string
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from app.models.ticket import ApprovalTask, RefundRequest, Ticket, TicketRecord
from app.models.user import User
from app.models.order import Order
from app.schemas.ticket import (
    ApprovalReviewRequest,
    RefundRequestCreate,
    TicketAssignRequest,
    TicketCreateRequest,
    TicketListResponse,
    TicketResponse,
    TicketStatusUpdateRequest,
    TicketRecordResponse,
    RefundRequestResponse,
    ApprovalTaskResponse,
)


# ============================================================
# Helpers
# ============================================================

def _gen_ticket_no() -> str:
    """生成工单号：TKT-YYYYMMDD-XXXXXX"""
    date_str = date.today().strftime("%Y%m%d")
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"TKT-{date_str}-{suffix}"


def _gen_idempotency_key() -> str:
    """生成幂等键：IDMP-{UUID前8位}"""
    return f"IDMP-{uuid.uuid4().hex[:8]}"


def _ticket_to_response(t: Ticket) -> TicketResponse:
    """模型 → DTO。映射 records 和 assignee/username。"""
    records = sorted(t.records, key=lambda r: r.created_at or datetime.min) if t.records else []
    return TicketResponse(
        id=t.id,
        ticket_no=t.ticket_no,
        type=t.type,
        status=t.status,
        priority=t.priority,
        reason=t.reason,
        description=t.description,
        order_id=t.order_id,
        assigned_to=t.assigned_to,
        assignee_name=t.assignee.display_name if t.assignee else None,
        username=t.user.display_name or t.user.username if t.user else None,
        resolved_at=t.resolved_at,
        records=[
            TicketRecordResponse(
                id=r.id,
                action=r.action,
                content=r.content,
                operator_name=r.operator.display_name if r.operator else None,
                created_at=r.created_at,
            )
            for r in records
        ],
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


# ============================================================
# 工单管理
# ============================================================

async def create_ticket(
    user_id: uuid.UUID,
    data: TicketCreateRequest,
) -> TicketResponse:
    """客户创建工单。

    规则：
    - 一个用户可以对同一订单创建多个不同类型的工单
    - 初始状态为 pending
    - 记录第一条 TicketRecord
    """
    async with AsyncSessionLocal() as db:
        # 校验订单存在且属于该用户
        if data.order_id:
            result = await db.execute(
                select(Order).where(Order.id == data.order_id, Order.user_id == user_id)
            )
            order = result.scalar_one_or_none()
            if not order:
                raise NotFoundException("订单不存在或不属于当前用户")

        ticket = Ticket(
            ticket_no=_gen_ticket_no(),
            user_id=user_id,
            order_id=data.order_id,
            type=data.type.value,
            status="pending",
            priority="normal",
            reason=data.reason,
            description=data.description,
        )
        db.add(ticket)
        await db.flush()

        # 第一条处理记录
        record = TicketRecord(
            ticket_id=ticket.id,
            operator_id=user_id,
            action="created",
            content=f"客户提交工单（类型: {data.type.value}）",
        )
        db.add(record)
        await db.commit()

        # 重新查询以加载关联关系
        result = await db.execute(
            select(Ticket)
            .where(Ticket.id == ticket.id)
            .options(
                selectinload(Ticket.records).selectinload(TicketRecord.operator),
                selectinload(Ticket.assignee),
                selectinload(Ticket.user),
            )
        )
        return _ticket_to_response(result.scalar_one())


async def get_ticket(user: User, ticket_id: uuid.UUID) -> TicketResponse:
    """查看单个工单详情。

    权限：
    - 普通用户只能看自己的
    - admin / agent / approver 可以看全部
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(
                selectinload(Ticket.records).selectinload(TicketRecord.operator),
                selectinload(Ticket.assignee),
                selectinload(Ticket.user),
            )
        )
        ticket = result.scalar_one_or_none()
        if not ticket:
            raise NotFoundException("工单不存在")

        if user.role not in ("admin", "agent", "approver") and ticket.user_id != user.id:
            raise ForbiddenException("无权查看此工单")

        return _ticket_to_response(ticket)


async def list_tickets(
    user: User,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    type_: str | None = None,
) -> TicketListResponse:
    """工单列表（分页+筛选）。

    权限：
    - 普通用户只能看自己的
    - admin / agent / approver 可以看到全部
    """
    async with AsyncSessionLocal() as db:
        base = select(Ticket).options(
            selectinload(Ticket.records).selectinload(TicketRecord.operator),
            selectinload(Ticket.assignee),
            selectinload(Ticket.user),
        )

        # 权限过滤
        if user.role not in ("admin", "agent", "approver"):
            base = base.where(Ticket.user_id == user.id)

        # 筛选
        if status:
            base = base.where(Ticket.status == status)
        if type_:
            base = base.where(Ticket.type == type_)

        # 分页
        count_q = select(func.count()).select_from(base.subquery())
        total = (await db.execute(count_q)).scalar_one()

        offset = (page - 1) * page_size
        result = await db.execute(base.order_by(Ticket.created_at.desc()).offset(offset).limit(page_size))
        tickets = result.scalars().all()

        return TicketListResponse(
            items=[_ticket_to_response(t) for t in tickets],
            total=total,
            page=page,
            page_size=page_size,
        )


async def update_ticket_status(
    user: User,
    ticket_id: uuid.UUID,
    data: TicketStatusUpdateRequest,
) -> TicketResponse:
    """处理工单（agent/admin）。

    action 取值：
    - assign: 将工单分配给某个客服
    - process: 标记为处理中
    - reject: 拒绝工单
    - complete: 完成工单
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(selectinload(Ticket.records))
        )
        ticket = result.scalar_one_or_none()
        if not ticket:
            raise NotFoundException("工单不存在")

        # 权限
        if user.role not in ("admin", "agent"):
            raise ForbiddenException("只有客服或管理员可以处理工单")

        comment = data.comment or ""

        if data.action == "assign":
            if not data.assigned_to:
                raise BadRequestException("assign 操作需要提供 agent_id")
            ticket.assigned_to = data.assigned_to
            ticket.status = "agent_processing"
            comment = comment or f"已指派给客服 {data.assigned_to}"

        elif data.action == "process":
            ticket.status = "agent_processing"
            comment = comment or "客服开始处理工单"

        elif data.action == "reject":
            ticket.status = "rejected"
            comment = comment or "工单已拒绝"

        elif data.action == "complete":
            ticket.status = "completed"
            ticket.resolved_at = datetime.utcnow()
            comment = comment or "工单已完成"

        else:
            raise BadRequestException(f"未知操作类型: {data.action}")

        record = TicketRecord(
            ticket_id=ticket.id,
            operator_id=user.id,
            action=data.action,
            content=comment,
        )
        db.add(record)
        await db.commit()

        pass  # expire_all removed — avoid MissingGreenlet
        result = await db.execute(
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(
                selectinload(Ticket.records).selectinload(TicketRecord.operator),
                selectinload(Ticket.assignee),
                selectinload(Ticket.user),
            )
        )
        return _ticket_to_response(result.scalar_one())


# ============================================================
# 退款 & 审批
# ============================================================

async def create_refund_request(
    user: User,
    ticket_id: uuid.UUID,
    data: RefundRequestCreate,
) -> RefundRequestResponse:
    """为客户工单创建退款申请。

    规则：
    - 只有工单所属客户可以申请退款
    - 工单类型必须是 refund
    - 幂等键：同一请求不重复创建
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Ticket).where(Ticket.id == ticket_id)
        )
        ticket = result.scalar_one_or_none()
        if not ticket:
            raise NotFoundException("工单不存在")

        if ticket.user_id != user.id:
            raise ForbiddenException("只能为自己的工单申请退款")

        if ticket.type != "refund":
            raise BadRequestException("只有退款类型工单才能申请退款")

        # 幂等控制：相同 idempotency_key 直接返回已有记录
        if data.idempotency_key:
            existing_key = await db.execute(
                select(RefundRequest).where(
                    RefundRequest.idempotency_key == data.idempotency_key
                )
            )
            dup = existing_key.scalar_one_or_none()
            if dup:
                return RefundRequestResponse(
                    id=dup.id,
                    ticket_id=dup.ticket_id,
                    amount=dup.amount,
                    reason=dup.reason,
                    status=dup.status,
                    idempotency_key=dup.idempotency_key,
                    reviewed_by=dup.reviewed_by,
                    reviewer_name=None,
                    reviewed_at=dup.reviewed_at,
                    executed_at=dup.executed_at,
                    created_at=dup.created_at,
                    updated_at=dup.updated_at,
                )

        # 检查同 ticket 是否已有 pending 退款
        existing = await db.execute(
            select(RefundRequest).where(
                RefundRequest.ticket_id == ticket_id,
                RefundRequest.status == "pending",
            )
        )
        if existing.scalar_one_or_none():
            raise BadRequestException("该工单已有待处理的退款申请")

        refund = RefundRequest(
            ticket_id=ticket_id,
            amount=data.amount,
            reason=data.reason,
            idempotency_key=data.idempotency_key or _gen_idempotency_key(),
            status="pending",
        )
        db.add(refund)

        # 更新工单状态
        ticket.status = "pending_approval"
        record = TicketRecord(
            ticket_id=ticket.id,
            operator_id=user.id,
            action="refund_request",
            content=f"申请退款 {data.amount} 元，原因: {data.reason or '无'}",
        )
        db.add(record)
        await db.commit()

        # 创建审批任务
        approval = ApprovalTask(
            refund_request_id=refund.id,
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=72),  # 72 小时超时
        )
        db.add(approval)
        await db.commit()

        pass  # expire_all removed — avoid MissingGreenlet
        result = await db.execute(
            select(RefundRequest)
            .where(RefundRequest.id == refund.id)
            .options(selectinload(RefundRequest.reviewer))
        )
        refund = result.scalar_one()
        return RefundRequestResponse(
            id=refund.id,
            ticket_id=refund.ticket_id,
            amount=refund.amount,
            reason=refund.reason,
            status=refund.status,
            idempotency_key=refund.idempotency_key,
            reviewed_by=refund.reviewed_by,
            reviewer_name=refund.reviewer.display_name if refund.reviewer else None,
            reviewed_at=refund.reviewed_at,
            executed_at=None,
            created_at=refund.created_at,
            updated_at=refund.updated_at,
        )


async def review_approval(
    user: User,
    approval_id: uuid.UUID,
    data: ApprovalReviewRequest,
) -> ApprovalTaskResponse:
    """审批人处理退款审批。

    规则：
    - 只有 admin / approver 可以审批
    - 审批通过 → refund_request 状态变为 approved
    - 审批拒绝 → refund_request 状态变为 rejected
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(ApprovalTask)
            .where(ApprovalTask.id == approval_id)
            .options(selectinload(ApprovalTask.refund_request))
        )
        approval = result.scalar_one_or_none()
        if not approval:
            raise NotFoundException("审批任务不存在")

        if user.role not in ("admin", "approver"):
            raise ForbiddenException("只有审批人可以处理审批")

        if approval.status != "pending":
            raise BadRequestException(f"审批任务状态为 {approval.status}，无法再次处理")

        approval.status = data.action  # approved / rejected
        approval.comment = data.comment
        approval.decided_at = datetime.utcnow()
        approval.approver_id = user.id

        # 更新退款申请状态
        refund = approval.refund_request
        if refund:
            refund.status = "approved" if data.action == "approved" else "rejected"
            refund.reviewed_by = user.id
            refund.reviewed_at = datetime.utcnow()
            if data.action == "approved":
                refund.executed_at = datetime.utcnow()  # 模拟实时退款

            # 更新工单状态
            result = await db.execute(select(Ticket).where(Ticket.id == refund.ticket_id))
            ticket = result.scalar_one_or_none()
            if ticket:
                ticket.status = "completed" if data.action == "approved" else "rejected"
                ticket.resolved_at = datetime.utcnow()

        await db.commit()

        pass  # expire_all removed — avoid MissingGreenlet
        result = await db.execute(
            select(ApprovalTask)
            .where(ApprovalTask.id == approval_id)
            .options(selectinload(ApprovalTask.approver))
        )
        approval = result.scalar_one()
        return ApprovalTaskResponse(
            id=approval.id,
            refund_request_id=approval.refund_request_id,
            approver_id=approval.approver_id,
            approver_name=approval.approver.display_name if approval.approver else None,
            status=approval.status,
            comment=approval.comment,
            decided_at=approval.decided_at,
            expires_at=approval.expires_at,
            created_at=approval.created_at,
            updated_at=approval.updated_at,
        )


async def list_approvals(
    user: User,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
) -> dict:
    """分页查询审批任务。

    权限：
    - admin / approver → 查看全部审批任务
    - 普通用户 → 查看与自己工单相关的审批
    - 查询时自动将超时待审批任务标记为 expired
    """
    async with AsyncSessionLocal() as db:
        from app.models.order import Ticket

        base_query = select(ApprovalTask).options(
            selectinload(ApprovalTask.approver),
            selectinload(ApprovalTask.refund_request).selectinload(RefundRequest.ticket),
        )

        if status:
            base_query = base_query.where(ApprovalTask.status == status)

        # 普通用户只能看自己工单的审批
        if user.role not in ("admin", "approver"):
            base_query = base_query.join(
                RefundRequest, ApprovalTask.refund_request_id == RefundRequest.id
            ).join(
                Ticket, RefundRequest.ticket_id == Ticket.id
            ).where(Ticket.user_id == user.id)

        # 审批超时自动过期
        now_utc = datetime.now(timezone.utc)
        expired_query = (
            select(ApprovalTask)
            .where(
                ApprovalTask.status == "pending",
                ApprovalTask.expires_at.isnot(None),
                ApprovalTask.expires_at < now_utc,
            )
        )
        expired_result = await db.execute(expired_query)
        expired_count = 0
        for expired in expired_result.scalars():
            expired.status = "expired"
            expired.decided_at = now_utc.replace(tzinfo=None)
            expired.comment = "审批超时自动过期"
            expired_count += 1
        if expired_count:
            await db.commit()

        # count
        count_query = select(func.count()).select_from(base_query.subquery())
        total: int = (await db.execute(count_query)).scalar_one()

        # items
        items_query = base_query.offset((page - 1) * page_size).limit(page_size)
        items_result = await db.execute(items_query)
        approvals = items_result.unique().scalars().all()

        items = [
            ApprovalTaskResponse(
                id=appr.id,
                refund_request_id=appr.refund_request_id,
                approver_id=appr.approver_id,
                approver_name=appr.approver.display_name if appr.approver else None,
                status=appr.status,
                comment=appr.comment,
                decided_at=appr.decided_at,
                expires_at=appr.expires_at,
                created_at=appr.created_at,
                updated_at=appr.updated_at,
            )
            for appr in approvals
        ]

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }