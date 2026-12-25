"""
Auth 认证测试 — 注册 / 登录 / 刷新 / 个人信息

要求 PostgreSQL 已运行（docker-compose up -d）
"""

import time

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# ============================================================
# Helpers
# ============================================================
def _unique_username() -> str:
    return f"tuser_{int(time.perf_counter() * 1_000_000 % 10_000_000)}"


# ============================================================
# POST /api/v1/auth/register
# ============================================================
@pytest.mark.asyncio
async def test_register_success():
    """注册成功返回 201 + 用户信息。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    body = resp.json()
    assert body["code"] == 20000
    assert body["data"]["username"] == payload["username"]
    assert body["data"]["role"] == "customer"


@pytest.mark.asyncio
async def test_register_duplicate_username():
    """重复用户名返回 409。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409
    assert resp.json()["code"] == 40900


@pytest.mark.asyncio
async def test_register_short_password():
    """密码过短返回 422。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/register", json={
            "username": "shortpw", "password": "ab",
        })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_invalid_email():
    """无效邮箱格式返回 422。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/register", json={
            "username": _unique_username(), "password": "secret123", "email": "not-an-email",
        })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_missing_username():
    """缺少必填字段返回 422。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/register", json={"password": "secret123"})
    assert resp.status_code == 422


# ============================================================
# POST /api/v1/auth/login
# ============================================================
@pytest.mark.asyncio
async def test_login_success():
    """正确密码登录成功返回 token。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        resp = await client.post("/api/v1/auth/login", json=payload)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["username"] == payload["username"]


@pytest.mark.asyncio
async def test_login_wrong_password():
    """错误密码返回 401。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        resp = await client.post("/api/v1/auth/login", json={
            "username": payload["username"], "password": "wrong",
        })
    assert resp.status_code == 401
    assert resp.json()["code"] == 40100


@pytest.mark.asyncio
async def test_login_nonexistent_user():
    """不存在的用户返回 401。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/login", json={
            "username": "nonexistent_xyz_999", "password": "whatever",
        })
    assert resp.status_code == 401


# ============================================================
# POST /api/v1/auth/refresh
# ============================================================
@pytest.mark.asyncio
async def test_refresh_success():
    """用 refresh token 换新 access token。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        login_resp = await client.post("/api/v1/auth/login", json=payload)
        refresh_token = login_resp.json()["data"]["refresh_token"]
        refresh_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_resp.status_code == 200
    assert "access_token" in refresh_resp.json()["data"]


@pytest.mark.asyncio
async def test_refresh_with_access_token_fails():
    """用 access token 代替 refresh token 返回 401。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        login_resp = await client.post("/api/v1/auth/login", json=payload)
        access_token = login_resp.json()["data"]["access_token"]
        resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_with_invalid_token():
    """乱写的 token 返回 401。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "garbage"})
    assert resp.status_code == 401


# ============================================================
# GET /api/v1/auth/me
# ============================================================
@pytest.mark.asyncio
async def test_me_success():
    """验证 token 后返回用户信息。"""
    payload = {"username": _unique_username(), "password": "secret123"}
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/v1/auth/register", json=payload)
        login_resp = await client.post("/api/v1/auth/login", json=payload)
        access_token = login_resp.json()["data"]["access_token"]
        resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert resp.status_code == 200
    assert resp.json()["data"]["username"] == payload["username"]


@pytest.mark.asyncio
async def test_me_no_auth():
    """无 Authorization header 返回 422（Header(...) 是必填字段）。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_me_bad_token():
    """无效 token 返回 401。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer bad.token.here"})
    assert resp.status_code == 401