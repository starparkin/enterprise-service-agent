"""
Tests — 数据库连接测试

运行方式：
    cd backend
    pytest tests/test_database.py -v
"""

import pytest
from sqlalchemy import text

from app.core.database import engine, AsyncSessionLocal


# ============================================================
# Engine 连接测试
# ============================================================
@pytest.mark.asyncio
async def test_engine_connect_and_ping():
    """测试 Engine 能成功连接 PostgreSQL 并执行 SELECT 1。"""
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        row = result.fetchone()
        assert row is not None
        assert row[0] == 1


@pytest.mark.asyncio
async def test_engine_connect_twice_separate_connections():
    """测试两次独立连接均正常——验证连接池复用工作正常。"""
    async with engine.connect() as conn1:
        r1 = await conn1.execute(text("SELECT 1"))
        assert r1.fetchone()[0] == 1

    async with engine.connect() as conn2:
        r2 = await conn2.execute(text("SELECT 1"))
        assert r2.fetchone()[0] == 1


# ============================================================
# Session 测试
# ============================================================
@pytest.mark.asyncio
async def test_session_creation():
    """测试 AsyncSession 能正常创建和执行查询。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(text("SELECT 1"))
        row = result.fetchone()
        assert row is not None
        assert row[0] == 1


@pytest.mark.asyncio
async def test_session_commit_and_rollback():
    """测试事务提交和回滚不报错。"""
    # 提交
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT 1"))
        await session.commit()

    # 回滚（即使没有实际写操作，显式回滚也不应报错）
    async with AsyncSessionLocal() as session:
        await session.execute(text("SELECT 1"))
        await session.rollback()