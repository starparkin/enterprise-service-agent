"""
Order Service — 订单业务逻辑层

职责：
- 订单 + 订单明细 + 物流多表事务
- 金额计算（下单时记录快照单价）
- 订单状态机（pending → paid → shipped → delivered → completed）
"""

import secrets
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
)
from app.models.order import Order, OrderItem, Logistics
from app.models.product import Product
from app.schemas.order import OrderCreate, OrderStatusUpdate


# ============================================================
# Helpers
# ============================================================

def _generate_order_no() -> str:
    """生成业务友好的订单号：ORD-YYYYMMDDHHmmss-XXXXXX"""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    rand = secrets.token_hex(3).upper()
    return f"ORD-{ts}-{rand}"


async def _get_order_or_404(db: AsyncSession, order_id: uuid.UUID) -> Order:
    """根据 ID 获取订单，不存在则 404。"""
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.logistics))
        .where(Order.id == order_id)
    )
    result = await db.execute(stmt)
    order = result.scalars().unique().one_or_none()
    if order is None:
        raise NotFoundException(f"订单(id={order_id})不存在")
    return order


# ============================================================
# Query
# ============================================================

async def list_orders(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    user_id: uuid.UUID | None = None,
    status: str | None = None,
) -> tuple[list[Order], int]:
    """查询订单列表（分页 + 按用户 + 按状态）。"""
    base = select(Order)

    if user_id is not None:
        base = base.where(Order.user_id == user_id)
    if status is not None:
        base = base.where(Order.status == status)

    # 总数
    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # 分页（按创建时间倒序）
    stmt = (
        base
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = (await db.execute(stmt)).scalars().unique().all()
    return list(items), total


async def get_order(db: AsyncSession, order_id: uuid.UUID) -> Order:
    """获取订单详情（含明细 + 物流）。"""
    return await _get_order_or_404(db, order_id)


# ============================================================
# Mutations
# ============================================================

async def create_order(
    db: AsyncSession, user_id: uuid.UUID, data: OrderCreate
) -> Order:
    """创建订单 — 一个事务写入 orders + order_items 两张表。

    业务流程：
    1. 校验每个 product_id 存在且上架
    2. 锁定商品当前单价（快照模式）
    3. 创建订单主记录（order_no = ORD-...+随机后缀）
    4. 批量创建订单明细（subtotal = unit_price × quantity）
    5. 汇总 total_amount 回写订单
    """
    # 1. 去重检查
    product_ids = [item.product_id for item in data.items]
    if len(product_ids) != len(set(product_ids)):
        raise BadRequestException("同一商品出现多次，请合并数量")

    # 2. 校验商品存在且上架
    products_result = await db.execute(
        select(Product).where(
            Product.id.in_(product_ids),
            Product.is_active == True,  # noqa: E712
        )
    )
    products = {p.id: p for p in products_result.scalars().all()}

    missing = [str(pid) for pid in product_ids if pid not in products]
    if missing:
        raise BadRequestException(f"商品不存在或已下架: {', '.join(missing)}")

    # 2. 创建订单主记录
    order = Order(
        id=uuid.uuid4(),
        order_no=_generate_order_no(),
        user_id=user_id,
        status="pending",
        shipping_address=data.shipping_address,
        contact_name=data.contact_name,
        contact_phone=data.contact_phone,
        notes=data.notes,
    )
    db.add(order)
    await db.flush()  # 提前生成 order.id，供 OrderItem 使用

    # 3. 创建订单明细（锁定下单时单价）
    total = Decimal("0.00")
    for item_data in data.items:
        product = products[item_data.product_id]
        unit_price = product.price
        subtotal = unit_price * item_data.quantity

        order_item = OrderItem(
            id=uuid.uuid4(),
            order_id=order.id,
            product_id=item_data.product_id,
            quantity=item_data.quantity,
            unit_price=unit_price,
            subtotal=subtotal,
        )
        total += subtotal
        db.add(order_item)

    # 4. 回写总金额
    order.total_amount = total

    await db.commit()
    await db.refresh(order)

    # 重新加载完整数据（含 product.name）
    return await get_order(db, order.id)


async def cancel_order(
    db: AsyncSession, order_id: uuid.UUID, user_id: uuid.UUID, role: str
) -> Order:
    """取消订单。

    规则：
    - 只能取消 pending 状态的订单
    - 普通用户只能取消自己的订单，admin 可取消任何人的
    """
    order = await _get_order_or_404(db, order_id)

    # 权限检查
    if role != "admin" and order.user_id != user_id:
        raise ForbiddenException("无权操作此订单")

    # 状态检查
    if order.status != "pending":
        raise BadRequestException(f"订单当前状态为 '{order.status}'，不能取消（只能取消待支付订单）")

    order.status = "cancelled"
    await db.commit()
    await db.refresh(order)
    return order


async def update_order_status(
    db: AsyncSession, order_id: uuid.UUID, data: OrderStatusUpdate
) -> Order:
    """更新订单状态（admin 专用）。

    状态流转规则（简化版）：
    - pending → paid
    - paid → shipped
    - shipped → delivered
    - delivered → completed
    """
    order = await _get_order_or_404(db, order_id)

    valid_transitions: dict[str, list[str]] = {
        "pending": ["paid"],
        "paid": ["shipped"],
        "shipped": ["delivered"],
        "delivered": ["completed"],
    }

    allowed = valid_transitions.get(order.status, [])
    if data.status not in allowed:
        raise BadRequestException(
            f"不能将订单从 '{order.status}' 状态变更为 '{data.status}'。"
            f"允许的变更: {allowed}"
        )

    order.status = data.status
    await db.commit()
    await db.refresh(order)
    return order