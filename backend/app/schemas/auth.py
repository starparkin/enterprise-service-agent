"""
Schemas — 认证相关 Pydantic 模型
"""

from pydantic import BaseModel, EmailStr, Field


# ============================================================
# 请求体
# ============================================================
class RegisterRequest(BaseModel):
    """注册请求。"""

    username: str = Field(..., min_length=3, max_length=64, examples=["zhangsan"])
    password: str = Field(..., min_length=6, max_length=128, examples=["secret123"])
    display_name: str | None = Field(None, max_length=64, examples=["张三"])
    email: EmailStr | None = Field(None, examples=["zhangsan@example.com"])


class LoginRequest(BaseModel):
    """登录请求。"""

    username: str = Field(..., examples=["zhangsan"])
    password: str = Field(..., examples=["secret123"])


class RefreshTokenRequest(BaseModel):
    """刷新 Token 请求。"""

    refresh_token: str = Field(..., examples=["eyJ..."])