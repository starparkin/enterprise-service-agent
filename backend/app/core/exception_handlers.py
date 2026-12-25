"""
Core — 全局异常处理器

将所有异常转换为统一 JSON 响应格式：
    {
        "code": 40400,
        "message": "User not found",
        "details": null
    }
"""

import structlog
from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.exceptions import AppException

logger = structlog.get_logger(__name__)


# ============================================================
# 统一响应格式
# ============================================================
def error_response(
    status_code: int,
    code: int,
    message: str,
    details: object = None,
) -> JSONResponse:
    """构建标准错误响应。"""
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "details": details,
        },
    )


# ============================================================
# 异常处理器
# ============================================================
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """处理所有 AppException 及其子类。"""
    logger.warning(
        "app_exception",
        path=request.url.path,
        method=request.method,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        exc_type=type(exc).__name__,
    )
    return error_response(
        status_code=exc.status_code,
        code=exc.code or 50000,
        message=exc.message,
        details=exc.details,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 FastAPI/Starlette HTTPException。"""
    from starlette.exceptions import HTTPException as StarletteHTTPException

    status_code = exc.status_code if isinstance(exc, StarletteHTTPException) else 500
    detail = str(exc.detail) if isinstance(exc, StarletteHTTPException) else str(exc)

    logger.warning(
        "http_exception",
        path=request.url.path,
        method=request.method,
        status_code=status_code,
        detail=detail,
    )
    return error_response(
        status_code=status_code,
        code=status_code * 100,
        message=detail,
    )


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 Pydantic 请求体验证错误。"""
    from fastapi.exceptions import RequestValidationError

    if isinstance(exc, RequestValidationError):
        errors = exc.errors()
        logger.warning(
            "validation_error",
            path=request.url.path,
            method=request.method,
            errors=errors,
        )
        return error_response(
            status_code=422,
            code=42200,
            message="Request validation failed",
            details=errors,
        )

    # Fallback: should not reach here
    return await generic_exception_handler(request, exc)


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """捕获所有未预期的异常（500）。"""
    return error_response(
        status_code=500,
        code=50000,
        message="Internal server error",
    )