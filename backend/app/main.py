"""
Enterprise Service Agent — FastAPI Application Entry Point

启动方式：
    cd backend
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

访问：
    API 文档    http://localhost:8000/docs
    健康检查    http://localhost:8000/api/v1/health
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


# ============================================================
# Application Lifespan
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI 生命周期管理。"""
    # ---- startup ----
    print(f"[startup] {settings.APP_NAME} v{settings.APP_VERSION} is starting up...")
    print(f"[startup] Environment: {'DEBUG' if settings.DEBUG else 'PRODUCTION'}")
    print(f"[startup] Log level: {settings.LOG_LEVEL}")

    yield  # 应用运行中

    # ---- shutdown ----
    print(f"[shutdown] {settings.APP_NAME} is shutting down...")
    await engine.dispose()  # 释放数据库连接池


# ============================================================
# FastAPI Application
# ============================================================
app = FastAPI(
    title=settings.APP_NAME,
    description="企业智能售后运营 Agent 平台 — API 服务",
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,  # 生产环境可关闭文档
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# Health Check
# ============================================================
@app.get("/api/v1/health")
async def health_check():
    """健康检查接口 — 检查服务是否存活。"""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "debug": settings.DEBUG,
    }


@app.get("/api/v1/health/db")
async def db_health_check():
    """数据库连接检查 — 验证 PostgreSQL 是否可达。"""
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            row = result.fetchone()
        return {
            "database": "connected",
            "result": str(row[0]) if row else None,
        }
    except Exception as e:
        return {
            "database": "disconnected",
            "error": str(e),
        }