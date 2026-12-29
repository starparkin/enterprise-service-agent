"""
商品模型

字段对齐 docs/DATABASE.md §3.2 商品与订单。
"""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, Boolean, Numeric, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.order import OrderItem
    from app.models.ticket import Ticket


class ReturnPolicy(BaseModel):
    """售后政策表 — 定义每种商品的退换货规则。

    字段对齐 DATABASE.md §3.2：name, category, return_window_days,
    requires_unopened, refund_type, conditions, priority。
    """

    __tablename__ = "return_policies"

    name: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="政策名称"
    )
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="适用商品类别"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="政策详细说明（扩展字段）"
    )
    return_window_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=7, comment="可退货天数"
    )
    requires_unopened: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="是否需未拆封"
    )
    refund_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="full",
        comment="退款类型：full / partial / exchange_only"
    )
    conditions: Mapped[str | None] = mapped_column(
        Text, comment="适用条件（JSON 或 Markdown）"
    )
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="匹配优先级，数字越大越优先"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否启用"
    )

    # ---- 关系 ----
    products: Mapped[list["Product"]] = relationship("Product", back_populates="return_policy")

    def __repr__(self) -> str:
        return f"<ReturnPolicy(name={self.name!r})>"


class Product(BaseModel):
    """商品表。"""

    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, comment="SKU 编码"
    )
    name: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="商品名称"
    )
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="商品分类"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="商品描述"
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="单价"
    )
    return_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("return_policies.id"), comment="关联售后政策"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否上架"
    )

    # ---- 关系 ----
    return_policy: Mapped["ReturnPolicy | None"] = relationship("ReturnPolicy", back_populates="products")
    order_items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="product")

    def __repr__(self) -> str:
        return f"<Product(sku={self.sku!r}, name={self.name!r})>"