"""
测试 — 端到端集成冒烟测试

验证核心业务流程无断裂：注册 → 登录 → 访问受保护资源 → 刷新 Token → 再次访问
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def _unique_username() -> str:
    import time
    return f"smoke_{int(time.perf_counter() * 1_000_000 % 10_000_000)}"


@pytest.mark.asyncio
async def test_full_auth_flow():
    """
    完整认证流程冒烟测试：
    1. 注册新用户 → 201
    2. 登录 → 200 + access_token + refresh_token
    3. 用 access_token 访问 /me → 200（返回用户名一致）
    4. 用 refresh_token 刷新 → 200 + 新 access_token
    5. 用新 access_token 访问 /me → 200
    """
    payload = {"username": _unique_username(), "password": "smoke_test_123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)

    async with AsyncClient(transport=transport, base_url="http://test") as c:
        # 1. 注册
        reg = await c.post("/api/v1/auth/register", json=payload)
        assert reg.status_code == 201

        # 2. 登录
        login = await c.post("/api/v1/auth/login", json=payload)
        assert login.status_code == 200
        tokens = login.json()["data"]
        access = tokens["access_token"]
        refresh = tokens["refresh_token"]
        assert tokens["user"]["username"] == payload["username"]

        # 3. 访问 /me
        me = await c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
        assert me.status_code == 200
        assert me.json()["data"]["username"] == payload["username"]

        # 4. 刷新 Token（注：高速执行时新旧 token 可能相同——JWT 同 payload → 同签名）
        ref = await c.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
        assert ref.status_code == 200
        new_access = ref.json()["data"]["access_token"]

        # 5. 用新 token 访问 /me（真正重要的是新 token 有效）
        me2 = await c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"})
        assert me2.status_code == 200
        assert me2.json()["data"]["username"] == payload["username"]


@pytest.mark.asyncio
async def test_health_and_openapi_accessible():
    """冒烟：健康检查 + OpenAPI schema 均可访问。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        health = await c.get("/api/v1/health")
        assert health.status_code == 200

        schema = await c.get("/openapi.json")
        assert schema.status_code == 200

        docs = await c.get("/docs")
        assert docs.status_code == 200


@pytest.mark.asyncio
async def test_auth_protected_endpoints_without_token():
    """未登录无法访问 /me 和其他受保护接口。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        # 无 Authorization header → 422（Header(...) 是必填字段）
        me = await c.get("/api/v1/auth/me")
        assert me.status_code == 422


@pytest.mark.asyncio
async def test_deactivated_user_cannot_login():
    """
    冒烟：停用用户无法登录。
    这是一个向前看的测试——目前 is_active 字段存在但无法通过 API 设置，
    直接通过数据库更新来验证逻辑。
    """
    from app.core.database import AsyncSessionLocal
    from app.models.user import User
    from sqlalchemy import select

    payload = {"username": _unique_username(), "password": "smoke_test_123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)

    async with AsyncClient(transport=transport, base_url="http://test") as c:
        # 注册
        await c.post("/api/v1/auth/register", json=payload)

        # 通过数据库直接停用
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).where(User.username == payload["username"]))
            user = result.scalar_one()
            user.is_active = False
            await session.commit()

        # 登录应失败
        login = await c.post("/api/v1/auth/login", json=payload)
        assert login.status_code == 401

        # 恢复（清理）
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(User).where(User.username == payload["username"]))
            user = result.scalar_one()
            user.is_active = True
            await session.commit()