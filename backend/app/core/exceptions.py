"""
Core — 业务异常类

所有业务异常继承 AppException，由全局异常处理器统一捕获，
转换为标准 JSON 响应格式。
"""

from typing import Any


class AppException(Exception):
    """业务异常基类。

    所有业务逻辑抛出的异常都应继承此类。
    全局异常处理器只捕获 AppException 及其子类，
    其他异常统一作为 500 Internal Server Error 处理。
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 500,
        code: int | None = None,
        details: Any = None,
    ):
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details
        super().__init__(message)


class NotFoundException(AppException):
    """资源不存在 — 404"""

    def __init__(self, message: str = "Resource not found", details: Any = None):
        super().__init__(message, status_code=404, code=40400, details=details)


class BadRequestException(AppException):
    """请求参数错误 — 400"""

    def __init__(self, message: str = "Bad request", details: Any = None):
        super().__init__(message, status_code=400, code=40000, details=details)


class UnauthorizedException(AppException):
    """未认证 — 401"""

    def __init__(self, message: str = "Unauthorized", details: Any = None):
        super().__init__(message, status_code=401, code=40100, details=details)


class ForbiddenException(AppException):
    """无权限 — 403"""

    def __init__(self, message: str = "Forbidden", details: Any = None):
        super().__init__(message, status_code=403, code=40300, details=details)


class ConflictException(AppException):
    """资源冲突（如唯一键重复）— 409"""

    def __init__(self, message: str = "Conflict", details: Any = None):
        super().__init__(message, status_code=409, code=40900, details=details)


class TooManyRequestsException(AppException):
    """请求过于频繁 — 429"""

    def __init__(self, message: str = "Too many requests", details: Any = None):
        super().__init__(message, status_code=429, code=42900, details=details)


class InternalServerException(AppException):
    """内部错误 — 500。用于包装非预期的第三方错误"""

    def __init__(self, message: str = "Internal server error", details: Any = None):
        super().__init__(message, status_code=500, code=50000, details=details)