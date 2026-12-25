"""
Tests — 异常处理 & 日志 验证

运行方式：
    cd backend
    pytest tests/test_exceptions.py -v
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# ============================================================
# HTTP 异常（404 等 Starlette 内置异常）
# ============================================================
@pytest.mark.asyncio
async def test_404_not_found_returns_standard_format():
    """访问不存在的路由返回统一错误格式。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/nonexistent")

    assert response.status_code == 404
    body = response.json()
    assert "code" in body
    assert "message" in body
    assert body["code"] == 40400


# ============================================================
# 请求体验证异常（422）
# ============================================================
@pytest.mark.asyncio
async def test_422_validation_error_returns_standard_format():
    """发送非法请求体触发 Pydantic 验证错误。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/test/validation",
            json={"name": 123},  # name 应为 str，传 int 触发验证错误
        )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == 42200
    assert body["message"] == "Request validation failed"
    assert isinstance(body["details"], list)


# ============================================================
# AppException 子类
# ============================================================
@pytest.mark.asyncio
async def test_not_found_exception():
    """NotFoundException 返回 404 + 自定义消息。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/test/not-found")

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == 40400


@pytest.mark.asyncio
async def test_bad_request_exception():
    """BadRequestException 返回 400 + 自定义消息。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/test/bad-request")

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 40000


@pytest.mark.asyncio
async def test_conflict_exception():
    """ConflictException 返回 409。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/test/conflict")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == 40900


@pytest.mark.asyncio
async def test_internal_server_exception():
    """InternalServerException 返回 500。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/test/server-error")

    assert response.status_code == 500
    body = response.json()
    assert body["code"] == 50000


# ============================================================
# 未预期异常 → 500
# ============================================================
@pytest.mark.asyncio
async def test_unhandled_exception_returns_500():
    """未预期的 Python 异常返回 500 并隐藏内部错误信息。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/test/unhandled")

    assert response.status_code == 500
    body = response.json()
    assert body["code"] == 50000
    assert body["message"] == "Internal server error"
    # 细节不应泄露给客户端
    assert "division by zero" not in str(body)


# ============================================================
# 正常路由不受影响
# ============================================================
@pytest.mark.asyncio
async def test_normal_routes_still_work():
    """健康的接口仍返回 200，不受异常处理器影响。"""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"