"""
Order API 测试

覆盖：下单、查单、取消、状态更新 + 权限校验 + 异常场景

测试策略：DB 相关的测试通过 SQLAlchemy 直连准备数据，
然后通过 AsyncClient 测试 API 路由行为。
"""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.user import User
from app.models.product import Product
from app.models.order import Order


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


# ============================================================
# 测试数据辅助函数（直连 DB）
# ============================================================

async def _seed_admin(db: AsyncSession) -> User:
    """在 DB 中创建一个 admin 用户并返回。"""
    admin = User(
        id=uuid.uuid4(),
        username=f"admin_{uuid.uuid4().hex[:8]}",
        email=f"admin_{uuid.uuid4().hex[:8]}@test.com",
        hashed_password=hash_password("admin123"),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    await db.commit()
    await db.refresh(admin)
    return admin


async def _seed_user(db: AsyncSession) -> User:
    """在 DB 中创建一个普通用户并返回。"""
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"user_{uuid.uuid4().hex[:8]}@test.com",
        hashed_password=hash_password("pass123"),
        role="customer",
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _seed_product(db: AsyncSession) -> Product:
    """在 DB 中创建一个上架商品并返回。"""
    product = Product(
        id=uuid.uuid4(),
        sku=f"SKU-{uuid.uuid4().hex[:8]}",
        name="测试商品（订单测试用）",
        category="电子产品",
        price=199.00,
        is_active=True,
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return product


async def _login(client: AsyncClient, username: str, password: str) -> str:
    """登录并返回 access_token。"""
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": password,
    })
    data = resp.json()
    # 响应格式可能是 {"data": {"access_token": ...}} 或直接 {"access_token": ...}
    if "data" in data and data["data"]:
        return data["data"]["access_token"]
    return data.get("access_token", "")


async def _register_and_login(client: AsyncClient) -> str:
    """注册并登录一个新普通用户，返回 token。"""
    username = f"testuser_{uuid.uuid4().hex[:8]}"
    await client.post("/api/v1/auth/register", json={
        "username": username, "password": "pass123", "email": f"{username}@test.com",
    })
    return await _login(client, username, "pass123")


# ============================================================
# 不需要数据库的测试
# ============================================================

@pytest.mark.asyncio
async def test_create_order_no_auth():
    """未登录创建订单 → 401。"""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post("/api/v1/orders", json={
            "items": [{"product_id": "00000000-0000-0000-0000-000000000000", "quantity": 1}],
        })
        assert resp.status_code == 401


# ============================================================
# 404 测试（DB 不需要 seed，只需验证路由拦截）
# ============================================================

@pytest.mark.asyncio
async def test_get_order_not_found():
    """查询不存在的订单 → 404。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _register_and_login(client)
        fake_id = "00000000-0000-0000-0000-000000000000"
        resp = await client.get(
            f"/api/v1/orders/{fake_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404


# ============================================================
# 需要数据库 + seed 数据的测试
# ============================================================

@pytest.mark.asyncio
async def test_create_order_success():
    """正常下单 → 201，返回订单含明细。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        resp = await client.post(
            "/api/v1/orders",
            json={
                "items": [{"product_id": str(product.id), "quantity": 2}],
                "shipping_address": "北京市朝阳区测试路 1 号",
                "contact_name": "张三",
                "contact_phone": "13800138000",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["status"] == "pending"
        assert data["order_no"].startswith("ORD-")
        assert len(data["items"]) == 1
        assert data["items"][0]["quantity"] == 2
        assert data["items"][0]["unit_price"] == "199.00"
        assert data["items"][0]["subtotal"] == "398.00"
        assert data["total_amount"] == "398.00"
        assert data["shipping_address"] == "北京市朝阳区测试路 1 号"


@pytest.mark.asyncio
async def test_list_own_orders():
    """普通用户查看自己的订单列表。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # 下单
        await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {token}"},
        )

        # 查列表
        resp = await client.get(
            "/api/v1/orders",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1


@pytest.mark.asyncio
async def test_cancel_order():
    """取消 pending 订单 → 200，状态变为 cancelled。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # 下单
        create_resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        order_id = create_resp.json()["id"]

        # 取消
        cancel_resp = await client.patch(
            f"/api/v1/orders/{order_id}/cancel",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_cannot_cancel_non_pending():
    """已取消的订单不能再次取消 → 400。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        create_resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        order_id = create_resp.json()["id"]

        # 第一次取消
        await client.patch(
            f"/api/v1/orders/{order_id}/cancel",
            headers={"Authorization": f"Bearer {token}"},
        )

        # 第二次取消 → 400
        resp = await client.patch(
            f"/api/v1/orders/{order_id}/cancel",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_cannot_update_status_as_customer():
    """普通用户不能更新订单状态 → 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        create_resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        order_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "paid"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_cannot_see_others_order():
    """普通用户不能查看别人的订单 → 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user_a = await _seed_user(db)
        user_b = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token_a = await _login(client, user_a.username, "pass123")
        token_b = await _login(client, user_b.username, "pass123")

        # 用户 A 下单
        create_resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        order_id = create_resp.json()["id"]

        # 用户 B 尝试查看
        resp = await client.get(
            f"/api/v1/orders/{order_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_order_product_not_found():
    """下单时商品不存在或已下架 → 400。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        fake_pid = "00000000-0000-0000-0000-000000000000"
        resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": fake_pid, "quantity": 1}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_create_order_duplicate_products():
    """同一商品在 items 中出现多次 → 400（service 层拒绝）。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # service 层的去重：同一个 product_id 出现两次，合并数量
        resp = await client.post(
            "/api/v1/orders",
            json={
                "items": [
                    {"product_id": str(product.id), "quantity": 1},
                    {"product_id": str(product.id), "quantity": 2},
                ],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        # service 层检测到重复并拒绝
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_admin_update_order_status():
    """Admin 更新订单状态 → 200。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        admin = await _seed_admin(db)
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        user_token = await _login(client, user.username, "pass123")
        admin_token = await _login(client, admin.username, "admin123")

        # 用户下单
        create_resp = await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        order_id = create_resp.json()["id"]

        # admin 更新为 paid
        resp = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "paid"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "paid"

        # 继续更新为 shipped
        resp = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "shipped"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "shipped"

        # 非法状态流转（shipped → completed 跳过 delivered）
        resp = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "completed"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_admin_list_all_orders():
    """Admin 可以查看全部订单。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        admin = await _seed_admin(db)
        user = await _seed_user(db)
        product = await _seed_product(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        user_token = await _login(client, user.username, "pass123")
        admin_token = await _login(client, admin.username, "admin123")

        # 用户下单
        await client.post(
            "/api/v1/orders",
            json={"items": [{"product_id": str(product.id), "quantity": 1}]},
            headers={"Authorization": f"Bearer {user_token}"},
        )

        # admin 查全部
        resp = await client.get(
            "/api/v1/orders",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1