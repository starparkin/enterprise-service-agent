"""
Product & ReturnPolicy Schemas — 请求 / 响应 Pydantic 模型

对齐 docs/API_SPEC.md §2.3 商品管理。
"""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# ============================================================
# Product — 商品
# ============================================================

class ProductBase(BaseModel):
    """商品基础字段（创建 / 更新共用）。"""
    sku: str = Field(..., min_length=1, max_length=64, description="SKU 编码")
    name: str = Field(..., min_length=1, max_length=256, description="商品名称")
    category: str = Field(..., min_length=1, max_length=64, description="商品分类")
    description: str | None = Field(None, description="商品描述")
    price: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2, description="单价")
    return_policy_id: uuid.UUID | None = Field(None, description="关联售后政策 ID")
    is_active: bool = Field(True, description="是否上架")


class ProductCreate(ProductBase):
    """创建商品请求。"""
    pass


class ProductUpdate(BaseModel):
    """更新商品请求 — 所有字段可选，只更新传了值的字段。"""
    sku: str | None = Field(None, min_length=1, max_length=64, description="SKU 编码")
    name: str | None = Field(None, min_length=1, max_length=256, description="商品名称")
    category: str | None = Field(None, min_length=1, max_length=64, description="商品分类")
    description: str | None = Field(None, description="商品描述")
    price: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2, description="单价")
    return_policy_id: uuid.UUID | None = Field(None, description="关联售后政策 ID")
    is_active: bool | None = Field(None, description="是否上架")


class ProductResponse(ProductBase):
    """商品响应 — 返回给客户端的完整数据。"""
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductListResponse(BaseModel):
    """商品列表响应（分页）。"""
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int


# ============================================================
# ReturnPolicy — 售后政策
# ============================================================

class ReturnPolicyBase(BaseModel):
    """售后政策基础字段。"""
    name: str = Field(..., min_length=1, max_length=128, description="政策名称")
    category: str = Field(..., min_length=1, max_length=64, description="适用商品类别")
    description: str | None = Field(None, description="政策详细说明")
    return_window_days: int = Field(..., ge=0, description="可退货天数")
    requires_unopened: bool = Field(False, description="是否需未拆封")
    refund_type: str = Field("full", description="退款类型：full / partial / exchange_only")
    conditions: str | None = Field(None, description="适用条件（JSON）")
    priority: int = Field(0, ge=0, description="匹配优先级")
    is_active: bool = Field(True, description="是否启用")


class ReturnPolicyCreate(ReturnPolicyBase):
    """创建售后政策请求。"""
    pass


class ReturnPolicyUpdate(BaseModel):
    """更新售后政策请求。"""
    name: str | None = Field(None, min_length=1, max_length=128)
    category: str | None = Field(None, min_length=1, max_length=64)
    description: str | None = None
    return_window_days: int | None = Field(None, ge=0)
    requires_unopened: bool | None = None
    refund_type: str | None = None
    conditions: str | None = None
    priority: int | None = Field(None, ge=0)
    is_active: bool | None = None


class ReturnPolicyResponse(ReturnPolicyBase):
    """售后政策响应。"""
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}