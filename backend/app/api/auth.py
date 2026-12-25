"""
Auth Routes — 注册 / 登录 / 刷新 Token / 个人信息

路由前缀：/api/v1/auth
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import get_current_user, get_db
from app.core.exceptions import ConflictException, UnauthorizedException
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshTokenRequest, RegisterRequest

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


# ============================================================
# POST /api/v1/auth/register
# ============================================================
@router.post("/register", status_code=201)
async def register(body: RegisterRequest, db=Depends(get_db)):
    """注册新用户。用户名 / 邮箱唯一性由数据库约束保证。"""

    # 检查用户名唯一
    exist = await db.execute(select(User).where(User.username == body.username))
    if exist.scalar_one_or_none() is not None:
        raise ConflictException(f"用户名 {body.username} 已被注册")

    # 检查邮箱唯一（如果有）
    if body.email:
        exist_email = await db.execute(select(User).where(User.email == body.email))
        if exist_email.scalar_one_or_none() is not None:
            raise ConflictException(f"邮箱 {body.email} 已被注册")

    # 创建用户
    user = User(
        username=body.username,
        hashed_password=hash_password(body.password),
        display_name=body.display_name,
        email=body.email,
        role="customer",
    )
    db.add(user)
    await db.flush()

    return {
        "code": 20000,
        "message": "注册成功",
        "data": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "role": user.role,
        },
    }


# ============================================================
# POST /api/v1/auth/login
# ============================================================
@router.post("/login")
async def login(body: LoginRequest, db=Depends(get_db)):
    """登录，返回 access + refresh token。"""

    # 1. 查找用户
    result = await db.execute(select(User).where(User.username == body.username))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedException("用户名或密码错误")

    # 2. 验证密码
    if not verify_password(body.password, user.hashed_password):
        raise UnauthorizedException("用户名或密码错误")

    # 3. 检查是否停用
    if not user.is_active:
        raise UnauthorizedException("账号已被停用，请联系管理员")

    # 4. 更新最后登录时间
    user.last_login_at = datetime.now(timezone.utc)

    # 5. 生成 token
    token_data = {"sub": str(user.id), "username": user.username, "role": user.role}
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return {
        "code": 20000,
        "message": "登录成功",
        "data": {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "username": user.username,
                "display_name": user.display_name,
                "role": user.role,
            },
        },
    }


# ============================================================
# POST /api/v1/auth/refresh
# ============================================================
@router.post("/refresh")
async def refresh(body: RefreshTokenRequest, db=Depends(get_db)):
    """用 Refresh Token 换取新的 Access Token。"""

    # 1. 解码
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise UnauthorizedException("请使用 Refresh Token")

    user_id = payload.get("sub")
    if user_id is None:
        raise UnauthorizedException("Token 中缺少 sub 字段")

    # 2. 验证用户存在且启用
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedException("用户不存在或已停用")

    # 3. 签发新 access token（不更新 refresh token）
    token_data = {"sub": str(user.id), "username": user.username, "role": user.role}
    access_token = create_access_token(token_data)

    return {
        "code": 20000,
        "message": "Token 刷新成功",
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
        },
    }


# ============================================================
# GET /api/v1/auth/me
# ============================================================
@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    """获取当前登录用户的个人信息。"""
    return {
        "code": 20000,
        "message": "成功",
        "data": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
            "phone": user.phone,
            "role": user.role,
            "is_active": user.is_active,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
    }