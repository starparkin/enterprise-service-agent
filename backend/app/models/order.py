"""
订单模型

字段对齐 docs/DATABASE.md §3.2 商品与订单。
"""

import uuid
from decimal import Decimal
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, Integer, Numeric, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.product import Product
    from app.models.ticket import Ticket


class Order(BaseModel):
    """订单表 — 每次用户下单生成一条记录。"""

    __tablename__ = "orders"

    order_no: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, comment="订单号"
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, comment="下单用户"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", comment="订单状态"
    )
    total_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), comment="订单总金额"
    )
    shipping_address: Mapped[str | None] = mapped_column(
        Text, comment="收货地址"
    )
    contact_name: Mapped[str | None] = mapped_column(
        String(64), comment="收货人"
    )
    contact_phone: Mapped[str | None] = mapped_column(
        String(20), comment="收货电话"
    )
    notes: Mapped[str | None] = mapped_column(
        Text, comment="备注"
    )

    # ---- 关系 ----
    user: Mapped["User"] = relationship("User", back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="order")
    logistics: Mapped["Logistics | None"] = relationship("Logistics", back_populates="order", uselist=False)
    tickets: Mapped[list["Ticket"]] = relationship("Ticket", back_populates="order")

    def __repr__(self) -> str:
        return f"<Order(order_no={self.order_no!r}, status={self.status!r})>"


class OrderItem(BaseModel):
    """订单明细 — 一条记录对应订单中一件商品。"""

    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id"), nullable=False, comment="所属订单"
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id"), nullable=False, comment="商品"
    )
    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, comment="数量"
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="下单时单价"
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, comment="小计"
    )

    # ---- 关系 ----
    order: Mapped["Order"] = relationship("Order", back_populates="items")
    product: Mapped["Product"] = relationship("Product", back_populates="order_items")

    def __repr__(self) -> str:
        return f"<OrderItem(order_id={self.order_id!r}, product_id={self.product_id!r})>"


class Logistics(BaseModel):
    """物流表 — 一个订单最多一条物流记录。"""

    __tablename__ = "logistics"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id"), unique=True, nullable=False, comment="关联订单"
    )
    tracking_no: Mapped[str | None] = mapped_column(
        String(64), comment="快递单号"
    )
    carrier: Mapped[str | None] = mapped_column(
        String(64), comment="快递公司"
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", comment="物流状态"
    )
    shipped_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="发货时间"
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="签收时间"
    )

    # ---- 关系 ----
    order: Mapped["Order"] = relationship("Order", back_populates="logistics")

    def __repr__(self) -> str:
        return f"<Logistics(tracking_no={self.tracking_no!r})>"