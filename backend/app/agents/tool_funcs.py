"""
Agent 业务工具实现（任务 4.3）

10 个售后工具，全部通过 `registry` 全局注册表管理。

工具清单:
    订单类: get_order_info, get_order_list, get_logistics_info
    商品类: get_product_info, search_after_sales_policy
    工单类: get_ticket_status, get_refund_status,
             create_after_sales_ticket, submit_refund_request
    综合:   check_refund_eligibility

每个工具:
    - 自管理数据库会话（AsyncSessionLocal）
    - 返回 ToolResult（success / data / error）
    - 错误信息直接可读，由 Agent 循环展示给用户
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.tools import ToolResult, registry
from app.core.database import AsyncSessionLocal
from app.models.order import Logistics, Order, OrderItem
from app.models.product import Product, ReturnPolicy
from app.models.ticket import RefundRequest, Ticket
from app.models.user import User
from app.schemas.ticket import RefundRequestCreate, TicketCreateRequest
from app.services import ticket as ticket_service

logger = structlog.get_logger(__name__)


# ============================================================
# Helpers
# ============================================================

def _try_uuid(s: str) -> uuid.UUID | None:
    """将字符串转为 UUID，失败返回 None。"""
    try:
        return uuid.UUID(s)
    except (ValueError, AttributeError):
        return None


def _order_to_dict(o: Order) -> dict:
    return {
        "order_id": str(o.id),
        "order_no": o.order_no,
        "status": o.status,
        "total_amount": str(o.total_amount) if o.total_amount else None,
        "contact_name": o.contact_name,
        "contact_phone": o.contact_phone,
        "shipping_address": o.shipping_address,
        "notes": o.notes,
        "items": [
            {
                "product_id": str(item.product_id),
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "subtotal": str(item.subtotal),
            }
            for item in (o.items or [])
        ],
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "updated_at": o.updated_at.isoformat() if o.updated_at else None,
    }


# ============================================================
# 1. get_order_info
# ============================================================

@registry.decorator(
    name="get_order_info",
    description=(
        "根据订单号查询单个订单的详细信息，包括订单状态、金额、商品明细、收货地址。"
        "当用户提到具体的订单号时，优先使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "订单号，格式如 ORD-20240101000000-ABC123",
            }
        },
        "required": ["order_id"],
    },
)
async def get_order_info(order_id: str) -> ToolResult:
    async with AsyncSessionLocal() as db:
        # 按 order_no 或 UUID 查询
        uid = _try_uuid(order_id)
        if uid:
            stmt = (
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == uid)
            )
        else:
            stmt = (
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.order_no == order_id)
            )
        result = await db.execute(stmt)
        order = result.scalars().unique().one_or_none()

        if order is None:
            return ToolResult(success=False, error=f"订单 '{order_id}' 不存在，请确认订单号是否正确。")

        return ToolResult(success=True, data=_order_to_dict(order))


# ============================================================
# 2. get_order_list
# ============================================================

@registry.decorator(
    name="get_order_list",
    description=(
        "查询当前用户的订单列表，支持按状态筛选和分页。"
        "当用户问「我的订单」「最近买了什么」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["pending", "paid", "shipped", "delivered", "completed", "cancelled"],
                "description": "按订单状态筛选，不传则返回所有",
            },
            "page": {
                "type": "integer",
                "description": "页码，从 1 开始，默认 1",
                "default": 1,
            },
            "page_size": {
                "type": "integer",
                "description": "每页数量，默认 10，最大 50",
                "default": 10,
            },
        },
    },
)
async def get_order_list(
    user_id: str,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> ToolResult:
    uid = _try_uuid(user_id)
    if not uid:
        return ToolResult(success=False, error="用户身份无效，请重新登录。")

    async with AsyncSessionLocal() as db:
        stmt = select(Order).options(selectinload(Order.items))
        stmt = stmt.where(Order.user_id == uid)

        if status:
            stmt = stmt.where(Order.status == status)

        # 总数
        count_stmt = stmt.order_by(None)
        from sqlalchemy import func
        count_stmt = (
            select(func.count())
            .select_from(Order)
            .where(Order.user_id == uid)
        )
        if status:
            count_stmt = count_stmt.where(Order.status == status)
        total = (await db.execute(count_stmt)).scalar() or 0

        # 分页
        offset = max(0, (page - 1) * page_size)
        stmt = stmt.order_by(Order.created_at.desc()).offset(offset).limit(min(page_size, 50))
        result = await db.execute(stmt)
        orders = result.scalars().unique().all()

        return ToolResult(
            success=True,
            data={
                "total": total,
                "page": page,
                "page_size": page_size,
                "orders": [_order_to_dict(o) for o in orders],
            },
        )


# ============================================================
# 3. get_logistics_info
# ============================================================

@registry.decorator(
    name="get_logistics_info",
    description=(
        "根据订单号查询物流信息，包括快递公司、快递单号、物流状态、发货时间、签收时间。"
        "当用户问「货到哪了」「物流状态」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "订单号，格式如 ORD-20240101000000-ABC123",
            }
        },
        "required": ["order_id"],
    },
)
async def get_logistics_info(order_id: str) -> ToolResult:
    async with AsyncSessionLocal() as db:
        # 先找到订单
        uid = _try_uuid(order_id)
        if uid:
            stmt = select(Order).where(Order.id == uid)
        else:
            stmt = select(Order).where(Order.order_no == order_id)
        order = (await db.execute(stmt)).scalars().one_or_none()

        if order is None:
            return ToolResult(success=False, error=f"订单 '{order_id}' 不存在。")

        # 查物流
        log_stmt = select(Logistics).where(Logistics.order_id == order.id)
        logistics = (await db.execute(log_stmt)).scalars().one_or_none()

        if logistics is None:
            return ToolResult(
                success=True,
                data={
                    "order_id": str(order.id),
                    "order_no": order.order_no,
                    "logistics": None,
                    "message": "该订单暂无物流信息，可能尚未发货。",
                },
            )

        return ToolResult(
            success=True,
            data={
                "order_id": str(order.id),
                "order_no": order.order_no,
                "logistics": {
                    "carrier": logistics.carrier,
                    "tracking_no": logistics.tracking_no,
                    "status": logistics.status,
                    "shipped_at": logistics.shipped_at.isoformat() if logistics.shipped_at else None,
                    "delivered_at": logistics.delivered_at.isoformat() if logistics.delivered_at else None,
                },
            },
        )


# ============================================================
# 4. get_product_info
# ============================================================

@registry.decorator(
    name="get_product_info",
    description=(
        "根据商品 ID 或名称查询商品详细信息，包括价格、分类、库存。"
        "当用户询问某个商品的具体信息时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "product_id": {
                "type": "string",
                "description": "商品 ID（UUID）或 SKU 编码",
            },
            "product_name": {
                "type": "string",
                "description": "商品名称关键词，模糊匹配",
            },
        },
    },
)
async def get_product_info(
    product_id: str | None = None,
    product_name: str | None = None,
) -> ToolResult:
    if not product_id and not product_name:
        return ToolResult(success=False, error="请提供商品 ID 或商品名称。")

    async with AsyncSessionLocal() as db:
        product = None

        if product_id:
            uid = _try_uuid(product_id)
            if uid:
                product = await db.get(Product, uid)
            else:
                stmt = select(Product).where(Product.sku == product_id)
                product = (await db.execute(stmt)).scalars().one_or_none()

        if product is None and product_name:
            stmt = select(Product).where(Product.name.ilike(f"%{product_name}%"))
            result = await db.execute(stmt)
            products = result.scalars().all()
            if products:
                product = products[0]  # 取第一个匹配

        if product is None:
            hint = f"商品 '{product_id or product_name}' 不存在。"
            return ToolResult(success=False, error=hint)

        return ToolResult(
            success=True,
            data={
                "product_id": str(product.id),
                "sku": product.sku,
                "name": product.name,
                "category": product.category,
                "price": str(product.price) if product.price else None,
                "stock": product.stock,
                "description": product.description,
                "image_url": product.image_url,
                "is_active": product.is_active,
            },
        )


# ============================================================
# 5. search_after_sales_policy
# ============================================================

@registry.decorator(
    name="search_after_sales_policy",
    description=(
        "搜索售后/退货政策，支持按商品类别筛选。返回政策名称、退货窗口天数、退款类型、适用条件。"
        "当用户问「退货政策」「能不能退」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "商品类别，如 电子产品、服装、食品 等。不传则返回所有政策",
            },
            "keyword": {
                "type": "string",
                "description": "关键词搜索，匹配政策名称和说明",
            },
        },
    },
)
async def search_after_sales_policy(
    category: str | None = None,
    keyword: str | None = None,
) -> ToolResult:
    async with AsyncSessionLocal() as db:
        stmt = select(ReturnPolicy).where(ReturnPolicy.is_active == True)

        if category:
            stmt = stmt.where(ReturnPolicy.category.ilike(f"%{category}%"))

        if keyword:
            from sqlalchemy import or_
            stmt = stmt.where(
                or_(
                    ReturnPolicy.name.ilike(f"%{keyword}%"),
                    ReturnPolicy.conditions.ilike(f"%{keyword}%"),
                )
            )

        stmt = stmt.order_by(ReturnPolicy.priority.desc())
        result = await db.execute(stmt)
        policies = result.scalars().all()

        if not policies:
            return ToolResult(
                success=True,
                data={"policies": [], "message": "未找到匹配的售后政策。"},
            )

        return ToolResult(
            success=True,
            data={
                "policies": [
                    {
                        "policy_id": str(p.id),
                        "name": p.name,
                        "category": p.category,
                        "return_window_days": p.return_window_days,
                        "requires_unopened": p.requires_unopened,
                        "refund_type": p.refund_type,
                        "conditions": p.conditions,
                        "description": p.description,
                    }
                    for p in policies
                ]
            },
        )


# ============================================================
# 6. check_refund_eligibility
# ============================================================

@registry.decorator(
    name="check_refund_eligibility",
    description=(
        "检查指定订单是否符合退款条件。综合判断订单状态、售后政策窗口、商品类别。"
        "返回是否符合、原因、可退款金额预估。"
        "当用户问「能退款吗」「可以退货吗」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "订单号，格式如 ORD-20240101000000-ABC123",
            }
        },
        "required": ["order_id"],
    },
)
async def check_refund_eligibility(order_id: str) -> ToolResult:
    async with AsyncSessionLocal() as db:
        # 查订单
        uid = _try_uuid(order_id)
        if uid:
            stmt = (
                select(Order)
                .options(selectinload(Order.items).selectinload(OrderItem.product))
                .where(Order.id == uid)
            )
        else:
            stmt = (
                select(Order)
                .options(selectinload(Order.items).selectinload(OrderItem.product))
                .where(Order.order_no == order_id)
            )
        order = (await db.execute(stmt)).scalars().unique().one_or_none()

        if order is None:
            return ToolResult(success=False, error=f"订单 '{order_id}' 不存在。")

        # 1) 订单状态检查
        refundable_statuses = {"paid", "shipped", "delivered", "completed"}
        if order.status not in refundable_statuses:
            return ToolResult(
                success=True,
                data={
                    "eligible": False,
                    "order_id": str(order.id),
                    "order_no": order.order_no,
                    "order_status": order.status,
                    "reason": f"订单状态为「{order.status}」，不支持退款。只有已支付/已发货/已签收/已完成的订单可以申请退款。",
                },
            )

        # 2) 售后窗口检查（按订单创建时间）
        now = datetime.now(timezone.utc)
        elapsed_days = (now - order.created_at).days if order.created_at else 999

        # 收集订单中商品的类别
        categories = set()
        for item in (order.items or []):
            if item.product:
                categories.add(item.product.category)

        # 查这些类别的售后政策
        policy_stmt = select(ReturnPolicy).where(
            ReturnPolicy.category.in_(categories),
            ReturnPolicy.is_active == True,
        )
        policy_result = await db.execute(policy_stmt)
        policies = policy_result.scalars().all()

        # 找最宽松的政策窗口
        max_window = max((p.return_window_days for p in policies), default=7)
        within_window = elapsed_days <= max_window

        # 3) 预估可退金额
        estimated_amount = order.total_amount

        return ToolResult(
            success=True,
            data={
                "eligible": within_window,
                "order_id": str(order.id),
                "order_no": order.order_no,
                "order_status": order.status,
                "order_created_at": order.created_at.isoformat() if order.created_at else None,
                "elapsed_days": elapsed_days,
                "return_window_days": max_window,
                "estimated_refund_amount": str(estimated_amount) if estimated_amount else None,
                "reason": (
                    f"订单在 {max_window} 天退货窗口内（已过 {elapsed_days} 天），可以申请退款。"
                    if within_window
                    else f"订单已超过 {max_window} 天退货窗口（已过 {elapsed_days} 天），不符合退款条件。"
                ),
            },
        )


# ============================================================
# 7. create_after_sales_ticket
# ============================================================

@registry.decorator(
    name="create_after_sales_ticket",
    description=(
        "为用户创建售后工单。需要工单类型（refund/return/exchange/complaint）、原因和描述。"
        "当用户明确要求「创建工单」「我要退货」「我要投诉」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "关联的订单号",
            },
            "ticket_type": {
                "type": "string",
                "enum": ["refund", "return", "exchange", "complaint"],
                "description": "工单类型：refund=退款, return=退货, exchange=换货, complaint=投诉",
            },
            "reason": {
                "type": "string",
                "description": "申请原因，例如 商品破损、发错货、不想要了",
            },
            "description": {
                "type": "string",
                "description": "详细描述",
            },
        },
        "required": ["ticket_type", "reason"],
    },
)
async def create_after_sales_ticket(
    user_id: str,
    ticket_type: str,
    reason: str,
    order_id: str | None = None,
    description: str | None = None,
) -> ToolResult:
    user_uid = _try_uuid(user_id)
    if not user_uid:
        return ToolResult(success=False, error="用户身份无效。")

    async with AsyncSessionLocal() as db:
        # 兼容 LLM 传订单号或 UUID；服务层仍会校验订单归属。
        order_uid: uuid.UUID | None = None
        if order_id:
            order_uid = _try_uuid(order_id)
            stmt = (
                select(Order).where(Order.id == order_uid)
                if order_uid
                else select(Order).where(Order.order_no == order_id)
            )
            order = (await db.execute(stmt)).scalars().one_or_none()
            if order is None:
                return ToolResult(success=False, error=f"订单 '{order_id}' 不存在。")
            if order.user_id != user_uid:
                return ToolResult(success=False, error="该订单不属于当前用户，无法创建工单。")
            order_uid = order.id

    try:
        ticket = await ticket_service.create_ticket(
            user_uid,
            TicketCreateRequest(
                order_id=order_uid,
                type=ticket_type,
                reason=reason,
                description=description,
            ),
        )
    except ValueError as exc:
        return ToolResult(success=False, error=f"工单参数校验失败：{exc}")
    except Exception as exc:
        # AppException 的 message 给 LLM 可直接理解；其他异常不泄露内部细节。
        message = getattr(exc, "message", None)
        if message:
            return ToolResult(success=False, error=str(message))
        logger.exception("agent_create_ticket_failed", error=str(exc))
        return ToolResult(success=False, error="创建工单失败，请稍后重试。")

    return ToolResult(
        success=True,
        data={
            "ticket_id": str(ticket.id),
            "ticket_no": ticket.ticket_no,
            "type": ticket.type.value if hasattr(ticket.type, "value") else ticket.type,
            "status": ticket.status.value if hasattr(ticket.status, "value") else ticket.status,
            "reason": ticket.reason,
            "order_id": str(order_uid) if order_uid else None,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
            "message": f"工单 {ticket.ticket_no} 已创建成功，我们将尽快处理。",
        },
    )


# ============================================================
# 8. submit_refund_request
# ============================================================

@registry.decorator(
    name="submit_refund_request",
    description=(
        "对已有工单提交退款申请。需要工单号和退款原因。"
        "当用户说「申请退款」「我要退款」且已有工单时使用此工具。"
        "注意：必须先有工单才能提交退款申请。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "ticket_id": {
                "type": "string",
                "description": "工单号，格式如 TKT-20240101-ABC123",
            },
            "reason": {
                "type": "string",
                "description": "退款原因，例如 商品破损、发错货、不想要了",
            },
        },
        "required": ["ticket_id", "reason"],
    },
)
async def submit_refund_request(
    user_id: str,
    ticket_id: str,
    reason: str,
) -> ToolResult:
    user_uid = _try_uuid(user_id)
    if not user_uid:
        return ToolResult(success=False, error="用户身份无效。")

    async with AsyncSessionLocal() as db:
        # 支持工单号或 UUID；仅允许操作本人、refund 类型、尚未关闭的工单。
        ticket_uid = _try_uuid(ticket_id)
        stmt = (
            select(Ticket)
            .where(Ticket.id == ticket_uid)
            if ticket_uid
            else select(Ticket).where(Ticket.ticket_no == ticket_id)
        )
        ticket = (await db.execute(stmt)).scalars().one_or_none()

        if ticket is None:
            return ToolResult(success=False, error=f"工单 '{ticket_id}' 不存在。")

        if ticket.user_id != user_uid:
            return ToolResult(success=False, error="该工单不属于当前用户，无法提交退款。")

        if ticket.type != "refund":
            return ToolResult(success=False, error="只有退款类型工单才能申请退款。")

        refund_amount = None
        if ticket.order_id:
            order = await db.get(Order, ticket.order_id)
            if order and order.total_amount:
                refund_amount = order.total_amount
        if refund_amount is None or refund_amount <= 0:
            return ToolResult(success=False, error="工单未关联可退款金额的订单，无法提交退款。")

        user = await db.get(User, user_uid)

    try:
        refund = await ticket_service.create_refund_request(
            user,
            ticket.id,
            RefundRequestCreate(amount=refund_amount, reason=reason),
        )
    except Exception as exc:
        message = getattr(exc, "message", None)
        if message:
            return ToolResult(success=False, error=str(message))
        logger.exception("agent_submit_refund_failed", error=str(exc))
        return ToolResult(success=False, error="提交退款申请失败，请稍后重试。")

    return ToolResult(
        success=True,
        data={
            "refund_id": str(refund.id),
            "ticket_id": str(ticket.id),
            "ticket_no": ticket.ticket_no,
            "amount": str(refund.amount),
            "reason": refund.reason,
            "status": refund.status.value if hasattr(refund.status, "value") else refund.status,
            "requires_approval": True,
            "created_at": refund.created_at.isoformat() if refund.created_at else None,
            "message": f"退款申请已提交，金额 {refund.amount} 元，请等待审批。",
        },
    )


# ============================================================
# 9. get_ticket_status
# ============================================================

@registry.decorator(
    name="get_ticket_status",
    description=(
        "查询指定工单的当前状态和处理进度。"
        "当用户问「工单处理到哪了」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "ticket_id": {
                "type": "string",
                "description": "工单号，格式如 TKT-20240101-ABC123，或工单 UUID",
            },
        },
        "required": ["ticket_id"],
    },
)
async def get_ticket_status(ticket_id: str) -> ToolResult:
    async with AsyncSessionLocal() as db:
        uid = _try_uuid(ticket_id)
        if uid:
            stmt = (
                select(Ticket)
                .options(selectinload(Ticket.refund_requests))
                .where(Ticket.id == uid)
            )
        else:
            stmt = (
                select(Ticket)
                .options(selectinload(Ticket.refund_requests))
                .where(Ticket.ticket_no == ticket_id)
            )
        ticket = (await db.execute(stmt)).scalars().unique().one_or_none()

        if ticket is None:
            return ToolResult(success=False, error=f"工单 '{ticket_id}' 不存在。")

        refunds = []
        for r in ticket.refund_requests:
            refunds.append({
                "refund_id": str(r.id),
                "amount": str(r.amount),
                "reason": r.reason,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })

        return ToolResult(
            success=True,
            data={
                "ticket_id": str(ticket.id),
                "ticket_no": ticket.ticket_no,
                "type": ticket.type,
                "status": ticket.status,
                "priority": ticket.priority,
                "reason": ticket.reason,
                "description": ticket.description,
                "order_id": str(ticket.order_id) if ticket.order_id else None,
                "refund_requests": refunds,
                "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
                "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            },
        )


# ============================================================
# 10. get_refund_status
# ============================================================

@registry.decorator(
    name="get_refund_status",
    description=(
        "查询指定退款申请的审批状态。"
        "当用户问「退款到哪了」「退款审批通过了吗」时使用此工具。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "refund_id": {
                "type": "string",
                "description": "退款申请 ID（UUID），可从工单详情中获取",
            },
        },
        "required": ["refund_id"],
    },
)
async def get_refund_status(refund_id: str) -> ToolResult:
    uid = _try_uuid(refund_id)
    if not uid:
        return ToolResult(success=False, error=f"无效的退款申请 ID: {refund_id}")

    async with AsyncSessionLocal() as db:
        stmt = select(RefundRequest).where(RefundRequest.id == uid)
        refund = (await db.execute(stmt)).scalars().one_or_none()

        if refund is None:
            return ToolResult(success=False, error=f"退款申请 '{refund_id}' 不存在。")

        return ToolResult(
            success=True,
            data={
                "refund_id": str(refund.id),
                "ticket_id": str(refund.ticket_id),
                "amount": str(refund.amount),
                "reason": refund.reason,
                "status": refund.status,
                "created_at": refund.created_at.isoformat() if refund.created_at else None,
                "reviewed_at": refund.reviewed_at.isoformat() if refund.reviewed_at else None,
            },
        )
