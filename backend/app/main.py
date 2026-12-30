"""
Enterprise Service Agent — FastAPI Application Entry Point

启动方式：
    cd backend
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

访问：
    API 文档    http://localhost:8000/docs
    健康检查    http://localhost:8000/api/v1/health
"""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppException
from app.core.exception_handlers import (
    app_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.core.logging import get_logger, setup_logging

logger = get_logger(__name__)


# ============================================================
# Application Lifespan
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI 生命周期管理。"""
    # ---- startup ----
    setup_logging()
    logger.info(
        "app_starting",
        name=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
    )

    yield  # 应用运行中

    # ---- shutdown ----
    logger.info("app_shutting_down")
    await engine.dispose()
    logger.info("engine_disposed")


# ============================================================
# FastAPI Application
# ============================================================
app = FastAPI(
    title=settings.APP_NAME,
    description="企业智能售后运营 Agent 平台 — API 服务",
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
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
# 请求日志中间件
# ============================================================
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个 HTTP 请求的方法、路径、状态码和耗时。"""
    start_time = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start_time) * 1000

    logger.info(
        "request",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        elapsed_ms=round(elapsed_ms, 2),
    )
    return response


# ============================================================
# 全局异常处理器注册
# ============================================================
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


# ============================================================
# Application Routers
# ============================================================
# 认证路由（注册、登录、刷新、个人信息）
from app.api.auth import router as auth_router
app.include_router(auth_router)

# 商品管理路由
from app.api.products import product_router, policy_router
app.include_router(product_router)
app.include_router(policy_router)

# 订单管理路由
from app.api.orders import router as orders_router
app.include_router(orders_router)

# 工单 & 售后路由
from app.api.tickets import router as tickets_router, refund_router, approval_router
app.include_router(tickets_router)
app.include_router(refund_router)
app.include_router(approval_router)

# Test Routes（仅在 DEBUG 模式下注册，用于 pytest 验证异常处理）
if settings.DEBUG:
    from app.api.test_exception_routes import router as test_router
    app.include_router(test_router)

# 知识库 & RAG 路由
from app.api.rag import router as rag_router
app.include_router(rag_router)

# 智能客服会话、Agent SSE 与执行监控路由
from app.api.conversations import router as conversations_router
from app.api.agent import router as agent_router
from app.api.monitoring import router as monitoring_router
app.include_router(conversations_router)
app.include_router(agent_router)
app.include_router(monitoring_router)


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
        logger.error("db_health_check_failed", error=str(e))
        return {
            "database": "disconnected",
            "error": str(e),
        }
