"""
Order API — 订单管理路由

端点：
- POST   /api/v1/orders              — 创建订单
- GET    /api/v1/orders              — 订单列表
- GET    /api/v1/orders/{id}         — 订单详情
- PATCH  /api/v1/orders/{id}/cancel  — 取消订单
- PATCH  /api/v1/orders/{id}/status  — 更新订单状态（admin）
"""

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_db
from app.core.exceptions import ForbiddenException
from app.models.user import User
from app.schemas.order import (
    OrderCreate,
    OrderListResponse,
    OrderResponse,
    OrderStatusUpdate,
)
from app.services import order as order_service

router = APIRouter(prefix="/api/v1/orders", tags=["订单管理"])


# ============================================================
# 创建订单
# ============================================================

@router.post("", response_model=OrderResponse, status_code=201)
async def create_order(
    data: OrderCreate,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """用户下单 — 创建订单 + 明细。
    
    同一商品不能出现多次，应合并数量。
    """
    return await order_service.create_order(db, user.id, data)


# ============================================================
# 查询订单列表
# ============================================================

@router.get("", response_model=OrderListResponse)
async def list_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, description="订单状态筛选"),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """订单列表 — 普通用户只能看自己的，admin 看全部。"""
    filter_user_id: uuid.UUID | None = None
    if user.role != "admin":
        filter_user_id = user.id

    items, total = await order_service.list_orders(
        db,
        page=page,
        page_size=page_size,
        user_id=filter_user_id,
        status=status,
    )
    return OrderListResponse(items=items, total=total, page=page, page_size=page_size)


# ============================================================
# 查询订单详情
# ============================================================

@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """订单详情 — 普通用户只能看自己的，admin 看全部。"""
    order = await order_service.get_order(db, order_id)

    # 权限：本人或 admin
    if user.role != "admin" and order.user_id != user.id:
        raise ForbiddenException("无权查看此订单")

    return order


# ============================================================
# 取消订单
# ============================================================

@router.patch("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """取消订单 — 只能取消 pending 状态的订单。"""
    return await order_service.cancel_order(db, order_id, user.id, user.role)


# ============================================================
# 更新订单状态（admin）
# ============================================================

@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: uuid.UUID,
    data: OrderStatusUpdate,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """更新订单状态 — 仅 admin。"""
    if user.role != "admin":
        raise ForbiddenException("仅管理员可更新订单状态")
    return await order_service.update_order_status(db, order_id, data)