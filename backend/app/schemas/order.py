"""
Order Schemas — 请求 / 响应 Pydantic 模型

对齐 docs/API_SPEC.md §2.4 订单管理。
"""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# ============================================================
# OrderItem — 订单明细
# ============================================================

class OrderItemCreate(BaseModel):
    """下单时的商品项。"""
    product_id: uuid.UUID = Field(..., description="商品 ID")
    quantity: int = Field(..., gt=0, description="数量")


class OrderItemResponse(BaseModel):
    """订单明细响应。"""
    id: uuid.UUID
    order_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str = Field("", description="商品名称（JOIN 填充）")
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    model_config = {"from_attributes": True}


# ============================================================
# Order — 订单
# ============================================================

class OrderCreate(BaseModel):
    """创建订单请求。"""
    items: list[OrderItemCreate] = Field(..., min_length=1, description="订单商品列表")
    shipping_address: str | None = Field(None, max_length=500, description="收货地址")
    contact_name: str | None = Field(None, max_length=64, description="收货人")
    contact_phone: str | None = Field(None, max_length=20, description="收货电话")
    notes: str | None = Field(None, max_length=1000, description="备注")


class OrderStatusUpdate(BaseModel):
    """更新订单状态请求（仅 admin 可调用）。"""
    status: str = Field(
        ...,
        pattern=r"^(paid|shipped|delivered|completed)$",
        description="新状态：paid / shipped / delivered / completed",
    )


class OrderResponse(BaseModel):
    """订单响应。"""
    id: uuid.UUID
    order_no: str
    user_id: uuid.UUID
    status: str
    total_amount: Decimal | None
    shipping_address: str | None
    contact_name: str | None
    contact_phone: str | None
    notes: str | None
    items: list[OrderItemResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    """订单列表响应（分页）。"""
    items: list[OrderResponse]
    total: int
    page: int
    page_size: int