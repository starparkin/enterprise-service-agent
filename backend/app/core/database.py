"""
Core — 数据库连接管理

SQLAlchemy 2.0 异步引擎 + Session 工厂。
整个应用共享一个 Engine，每个请求创建独立的 AsyncSession。

组件关系：
    Engine（全局一个，管理连接池）
        └── AsyncSessionFactory（创建会话的工厂函数）
                └── AsyncSession（每次请求一个，用完即关）
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


# ============================================================
# Engine（全局单例）
# ============================================================
# echo=True 会在终端打印每一条 SQL，开发调试用，生产关掉
engine = create_async_engine(
    url=settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=10,            # 连接池常驻连接数
    max_overflow=20,          # 超出 pool_size 后最多额外创建的连接数
    pool_pre_ping=True,       # 从池中取连接前先发 SELECT 1 验证连接是否有效
)


# ============================================================
# AsyncSessionFactory
# ============================================================
# async_sessionmaker 是一个工厂函数，调用它就能得到一个 AsyncSession
# expire_on_commit=False 防止提交后访问已加载对象时再发一次查询
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ============================================================
# Base（所有模型的父类）
# ============================================================
class Base(DeclarativeBase):
    """
    所有 ORM 模型继承此类。
    SQLAlchemy 通过它发现所有表定义，生成 CREATE TABLE 语句。
    """
    pass


# ============================================================
# 依赖注入：获取数据库会话
# ============================================================
async def get_db() -> AsyncSession:
    """
    FastAPI 依赖注入，为每个请求创建独立的数据库会话。

    用法：
        @app.get("/orders")
        async def list_orders(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Order))
            return result.scalars().all()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()   # 请求正常结束时提交
        except Exception:
            await session.rollback()  # 任何异常就回滚
            raise
        # async with 退出时自动关闭 session，连接归还连接池