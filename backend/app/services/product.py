"""
Product Service — 商品 & 售后政策业务逻辑层

职责：
- 数据库 CRUD 操作
- 业务规则校验（如 SKU 唯一性）
- 分页与筛选
"""

import uuid

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictException, NotFoundException
from app.models.product import Product, ReturnPolicy
from app.schemas.product import (
    ProductCreate,
    ProductUpdate,
    ReturnPolicyCreate,
    ReturnPolicyUpdate,
)


# ============================================================
# Product
# ============================================================

async def list_products(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    category: str | None = None,
    keyword: str | None = None,
    is_active: bool | None = True,
) -> tuple[list[Product], int]:
    """查询商品列表（分页 + 分类筛选 + 关键词搜索 + 上架过滤）。

    Returns:
        (商品列表, 总数)
    """
    base = select(Product)

    # 条件过滤
    conditions = []
    if category:
        conditions.append(Product.category == category)
    if keyword:
        conditions.append(
            or_(
                Product.name.ilike(f"%{keyword}%"),
                Product.sku.ilike(f"%{keyword}%"),
                Product.description.ilike(f"%{keyword}%"),
            )
        )
    if is_active is not None:
        conditions.append(Product.is_active == is_active)

    if conditions:
        base = base.where(*conditions)

    # 总数
    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # 分页查询（按创建时间倒序）
    stmt = (
        base
        .options(selectinload(Product.return_policy))
        .order_by(Product.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = (await db.execute(stmt)).scalars().unique().all()

    return list(items), total


async def get_product(db: AsyncSession, product_id: uuid.UUID) -> Product:
    """根据 ID 获取商品。

    Raises:
        NotFoundException: 商品不存在。
    """
    product = await db.get(Product, product_id, options=[selectinload(Product.return_policy)])
    if product is None:
        raise NotFoundException(f"商品(id={product_id})不存在")
    return product


async def create_product(db: AsyncSession, data: ProductCreate) -> Product:
    """创建商品。

    Raises:
        ConflictException: SKU 已存在。
    """
    # SKU 唯一性校验
    existing = (await db.execute(
        select(Product).where(Product.sku == data.sku)
    )).scalar_one_or_none()
    if existing:
        raise ConflictException(f"SKU '{data.sku}' 已存在")

    product = Product(**data.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return product


async def update_product(
    db: AsyncSession, product_id: uuid.UUID, data: ProductUpdate
) -> Product:
    """更新商品 — 只更新传入的字段。

    Raises:
        NotFoundException: 商品不存在。
        ConflictException: 新 SKU 与其他商品冲突。
    """
    product = await get_product(db, product_id)

    # 如果更新了 SKU，检查唯一性
    if data.sku is not None and data.sku != product.sku:
        existing = (await db.execute(
            select(Product).where(Product.sku == data.sku, Product.id != product_id)
        )).scalar_one_or_none()
        if existing:
            raise ConflictException(f"SKU '{data.sku}' 已被其他商品使用")

    # 只更新传入的非 None 字段
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)

    await db.commit()
    await db.refresh(product)
    return product


async def delete_product(db: AsyncSession, product_id: uuid.UUID) -> None:
    """下架商品（软删除 — 设置 is_active=False）。

    Raises:
        NotFoundException: 商品不存在。
    """
    product = await get_product(db, product_id)
    product.is_active = False
    await db.commit()


# ============================================================
# ReturnPolicy
# ============================================================

async def list_return_policies(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    category: str | None = None,
) -> tuple[list[ReturnPolicy], int]:
    """查询售后政策列表（分页 + 按分类筛选）。"""
    base = select(ReturnPolicy)

    if category:
        base = base.where(ReturnPolicy.category == category)

    # 总数
    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # 分页（按优先级 + 创建时间倒序）
    stmt = (
        base
        .order_by(ReturnPolicy.priority.desc(), ReturnPolicy.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = (await db.execute(stmt)).scalars().all()

    return list(items), total


async def get_return_policy(db: AsyncSession, policy_id: uuid.UUID) -> ReturnPolicy:
    """根据 ID 获取售后政策。"""
    policy = await db.get(ReturnPolicy, policy_id)
    if policy is None:
        raise NotFoundException(f"售后政策(id={policy_id})不存在")
    return policy


async def create_return_policy(
    db: AsyncSession, data: ReturnPolicyCreate
) -> ReturnPolicy:
    """创建售后政策。"""
    policy = ReturnPolicy(**data.model_dump())
    db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return policy


async def update_return_policy(
    db: AsyncSession, policy_id: uuid.UUID, data: ReturnPolicyUpdate
) -> ReturnPolicy:
    """更新售后政策。"""
    policy = await get_return_policy(db, policy_id)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(policy, field, value)

    await db.commit()
    await db.refresh(policy)
    return policy


async def delete_return_policy(db: AsyncSession, policy_id: uuid.UUID) -> None:
    """停用售后政策（软删除）。"""
    policy = await get_return_policy(db, policy_id)
    policy.is_active = False
    await db.commit()