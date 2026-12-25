"""
API — 测试用异常路由（仅用于 pytest 验证异常处理器）

这些路由在实际运行中不应被调用，
仅挂载在 app 上供 test_exceptions.py 用来触发各种异常。
"""

from pydantic import BaseModel
from fastapi import APIRouter

from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    InternalServerException,
    NotFoundException,
)

router = APIRouter(prefix="/api/v1/test", tags=["test"])


# ============================================================
# Pydantic 验证模型
# ============================================================
class TestModel(BaseModel):
    name: str
    age: int


# ============================================================
# 测试路由（各抛出一种异常）
# ============================================================
@router.get("/not-found")
async def trigger_not_found():
    """触发 NotFoundException（404）。"""
    raise NotFoundException(message="Test resource not found")


@router.get("/bad-request")
async def trigger_bad_request():
    """触发 BadRequestException（400）。"""
    raise BadRequestException(message="Test bad request")


@router.get("/conflict")
async def trigger_conflict():
    """触发 ConflictException（409）。"""
    raise ConflictException(message="Test conflict")


@router.get("/server-error")
async def trigger_server_error():
    """触发 InternalServerException（500）。"""
    raise InternalServerException(message="Test internal error")


@router.get("/unhandled")
async def trigger_unhandled():
    """触发未预期的 Python 异常（ZeroDivisionError → 500）。"""
    result = 1 / 0  # noqa: F841
    return {"result": result}


@router.post("/validation")
async def trigger_validation(body: TestModel):
    """触发 Pydantic 请求体验证错误（422）。"""
    # 正常不会执行到这里，因为 Pydantic 在进入函数前就抛出 RequestValidationError
    return {"received": body.model_dump()}