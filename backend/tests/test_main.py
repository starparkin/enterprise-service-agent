"""
Tests — FastAPI 基础应用 + 配置管理测试

运行方式：
    cd backend
    pytest tests/test_main.py -v
"""

from httpx import ASGITransport, AsyncClient
import pytest

from app.main import app
from app.core.config import settings


# ============================================================
# 健康检查
# ============================================================
@pytest.mark.asyncio
async def test_health_check():
    """测试健康检查接口返回 200 和预期内容。"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "Enterprise Service Agent"
    assert data["version"] == "0.1.0"
    assert isinstance(data["debug"], bool)


# ============================================================
# API 文档
# ============================================================
@pytest.mark.asyncio
async def test_docs_accessible():
    """测试 Swagger 文档页面可访问。"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/docs")

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_openapi_schema():
    """测试 OpenAPI schema 可生成。"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Enterprise Service Agent"


# ============================================================
# 配置管理
# ============================================================
class TestSettings:
    """测试配置加载是否正确。"""

    def test_app_name_default(self):
        """测试应用名称默认值。"""
        assert settings.APP_NAME == "Enterprise Service Agent"

    def test_database_url_format(self):
        """测试 DATABASE_URL 属性生成正确的连接字符串。"""
        url = settings.DATABASE_URL
        assert url.startswith("postgresql+asyncpg://")
        assert settings.DB_NAME in url
        assert str(settings.DB_PORT) in url

    def test_redis_url_format(self):
        """测试 Redis URL 属性生成正确的连接字符串。"""
        url = settings.REDIS_URL
        assert url.startswith("redis://")
        assert str(settings.REDIS_PORT) in url

    def test_debug_default_in_dev(self):
        """测试开发环境 DEBUG 默认为 True。"""
        assert settings.DEBUG is True

    def test_app_version_format(self):
        """测试版本号格式。"""
        assert "." in settings.APP_VERSION
        parts = settings.APP_VERSION.split(".")
        assert len(parts) == 3
        for part in parts:
            assert part.isdigit()