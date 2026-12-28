"""
Product API Routes — 商品管理 & 售后政策管理

路由前缀：/api/v1/products 和 /api/v1/return-policies
权限：查询 = 已认证，增删改 = admin 专属
"""

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user, get_db
from app.core.exceptions import ForbiddenException
from app.models.user import User
from app.schemas.product import (
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
    ReturnPolicyCreate,
    ReturnPolicyResponse,
    ReturnPolicyUpdate,
)
from app.services import product as product_service

# ---- 商品路由 ----
product_router = APIRouter(prefix="/api/v1/products", tags=["商品管理"])

# ---- 售后政策路由 ----
policy_router = APIRouter(prefix="/api/v1/return-policies", tags=["售后政策"])


def _require_admin(user: User) -> None:
    """仅 admin 角色可执行写操作。"""
    if user.role != "admin":
        raise ForbiddenException("仅管理员可执行此操作")


# ============================================================
# Product — 查询接口（已认证即可）
# ============================================================

@product_router.get("", response_model=ProductListResponse)
async def list_products(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    category: str | None = Query(None, description="商品分类"),
    keyword: str | None = Query(None, description="关键词搜索（名称/SKU/描述）"),
    db=Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """商品列表（分页 + 分类筛选 + 关键词搜索）。"""
    items, total = await product_service.list_products(
        db, page=page, page_size=page_size, category=category, keyword=keyword,
    )
    return ProductListResponse(
        items=[ProductResponse.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@product_router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: uuid.UUID,
    db=Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """商品详情。"""
    product = await product_service.get_product(db, product_id)
    return ProductResponse.model_validate(product)


# ============================================================
# Product — 管理接口（admin 专属）
# ============================================================

@product_router.post("", response_model=ProductResponse, status_code=201)
async def create_product(
    body: ProductCreate,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新增商品。"""
    _require_admin(user)
    product = await product_service.create_product(db, body)
    return ProductResponse.model_validate(product)


@product_router.put("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: uuid.UUID,
    body: ProductUpdate,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新商品 — 只更新传入的字段。"""
    _require_admin(user)
    product = await product_service.update_product(db, product_id, body)
    return ProductResponse.model_validate(product)


@product_router.delete("/{product_id}", status_code=204)
async def delete_product(
    product_id: uuid.UUID,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """下架商品（软删除）。"""
    _require_admin(user)
    await product_service.delete_product(db, product_id)


# ============================================================
# ReturnPolicy — 查询接口（已认证即可）
# ============================================================

@policy_router.get("", response_model=list[ReturnPolicyResponse])
async def list_return_policies(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    category: str | None = Query(None, description="适用商品类别"),
    db=Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """售后政策列表（分页 + 分类筛选）。"""
    items, _total = await product_service.list_return_policies(
        db, page=page, page_size=page_size, category=category,
    )
    return [ReturnPolicyResponse.model_validate(p) for p in items]


@policy_router.get("/{policy_id}", response_model=ReturnPolicyResponse)
async def get_return_policy(
    policy_id: uuid.UUID,
    db=Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """售后政策详情。"""
    policy = await product_service.get_return_policy(db, policy_id)
    return ReturnPolicyResponse.model_validate(policy)


# ============================================================
# ReturnPolicy — 管理接口（admin 专属）
# ============================================================

@policy_router.post("", response_model=ReturnPolicyResponse, status_code=201)
async def create_return_policy(
    body: ReturnPolicyCreate,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """新增售后政策。"""
    _require_admin(user)
    policy = await product_service.create_return_policy(db, body)
    return ReturnPolicyResponse.model_validate(policy)


@policy_router.put("/{policy_id}", response_model=ReturnPolicyResponse)
async def update_return_policy(
    policy_id: uuid.UUID,
    body: ReturnPolicyUpdate,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新售后政策。"""
    _require_admin(user)
    policy = await product_service.update_return_policy(db, policy_id, body)
    return ReturnPolicyResponse.model_validate(policy)


@policy_router.delete("/{policy_id}", status_code=204)
async def delete_return_policy(
    policy_id: uuid.UUID,
    db=Depends(get_db),
    user: User = Depends(get_current_user),
):
    """停用售后政策（软删除）。"""
    _require_admin(user)
    await product_service.delete_return_policy(db, policy_id)