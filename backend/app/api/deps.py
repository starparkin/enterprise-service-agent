"""
API — 常用依赖注入

用法：
    from app.api.deps import get_current_user
    @router.get("/me")
    async def me(user = Depends(get_current_user)):
        ...
"""

from fastapi import Depends, Header
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.core.security import decode_token
from app.models.user import User


async def get_db():
    """每个请求一个异步数据库 Session。"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_current_user(
    authorization: str | None = Header(None),
    db=Depends(get_db),
) -> User:
    """
    从 Authorization header 中提取 Bearer token 并返回当前用户。
    未登录 → 401；Token 无效 / 过期 → 401；用户不存在 / 停用 → 401。
    """
    # 0. 检查 header 是否存在
    if not authorization:
        raise UnauthorizedException("缺少 Authorization header")

    # 1. 提取 Bearer token
    if not authorization.startswith("Bearer "):
        raise UnauthorizedException("需要 Bearer Token，格式: Authorization: Bearer <token>")
    token = authorization.removeprefix("Bearer ")

    # 2. 解码 JWT
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise UnauthorizedException("请使用 Access Token（而非 Refresh Token）")

    user_id: str | None = payload.get("sub")
    if user_id is None:
        raise UnauthorizedException("Token 中缺少 sub 字段")

    # 3. 查数据库
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedException("用户不存在")
    if not user.is_active:
        raise ForbiddenException("账号已被停用")

    return user