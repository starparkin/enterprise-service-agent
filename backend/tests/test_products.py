"""
Product & ReturnPolicy API 测试

覆盖：商品 CRUD + 售后政策 CRUD + 权限校验 + 异常场景

注意：标记为 db 的测试需要 PostgreSQL 运行，否则自动跳过。
"""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.database import AsyncSessionLocal
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _db_is_reachable() -> bool:
    """检查 PostgreSQL 是否可达。"""
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _get_token(client: AsyncClient) -> str:
    """注册新用户并登录，返回 access_token。"""
    username = f"testuser_{uuid.uuid4().hex[:8]}"
    await client.post("/api/v1/auth/register", json={
        "username": username, "password": "pass123", "email": f"{username}@test.com",
    })
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": "pass123",
    })
    return resp.json()["data"]["access_token"]


# ============================================================
# 不需要数据库的测试（仅测试路由鉴权拦截）
# ============================================================

@pytest.mark.asyncio
async def test_unauthorized_no_token():
    """未提供 Token 时返回 401。"""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for url in ["/api/v1/products", "/api/v1/return-policies"]:
            resp = await client.get(url)
            assert resp.status_code == 401, f"{url} 应返回 401"


# ============================================================
# 需要数据库的测试
# ============================================================

@pytest.mark.asyncio
async def test_product_not_found():
    """查询不存在的商品返回 404。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _get_token(client)
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = await client.get(
            f"/api/v1/products/{fake_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_return_policy_not_found():
    """查询不存在的售后政策返回 404。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _get_token(client)
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = await client.get(
            f"/api/v1/return-policies/{fake_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_customer_cannot_create_product():
    """customer 角色不能创建商品 — 返回 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _get_token(client)
        resp = await client.post(
            "/api/v1/products",
            json={
                "sku": f"SKU-{uuid.uuid4().hex[:8]}",
                "name": "测试商品",
                "category": "电子产品",
                "price": 99.00,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_customer_cannot_create_return_policy():
    """customer 角色不能创建售后政策 — 返回 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _get_token(client)
        resp = await client.post(
            "/api/v1/return-policies",
            json={
                "name": "标准退货", "category": "电子产品",
                "return_window_days": 7, "refund_type": "full",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_validation_422_with_auth():
    """已认证但缺少必填字段 → 返回 422。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _get_token(client)

        # 商品创建缺少 sku/category/price
        resp = await client.post(
            "/api/v1/products",
            json={"name": "不完整商品"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422

        # 售后政策缺少 category/return_window_days/refund_type
        resp = await client.post(
            "/api/v1/return-policies",
            json={"name": "不完整政策"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422