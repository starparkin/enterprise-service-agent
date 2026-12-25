"""
conftest.py — Pytest 公共 fixture & 事件循环配置（Windows + asyncpg 适配）

问题背景：
    pytest-asyncio 0.24+ 默认每个测试函数有独立的 asyncio 事件循环。
    第一个测试结束时循环关闭，但 SQLAlchemy 引擎连接池中的 asyncpg 连接
    仍引用已关闭的循环 → 第二个测试报 "Future attached to a different loop"
    或 "Event loop is closed"。

解决方案：
    1. 所有异步测试共用一个 session 级别的事件循环
    2. Windows 上使用 SelectorEventLoop（Proactor 在 asyncpg 清理时不稳定）
    3. 测试全部结束后先释放引擎连接池，再关闭循环
"""

import asyncio
import sys
from typing import AsyncGenerator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest.fixture(scope="session")
def event_loop():
    """
    Session 级别事件循环，所有异步测试共享同一个循环。
    使用 SelectorEventLoop 兼容 Windows 下的 asyncpg。
    """
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def _database_engine_lifecycle() -> AsyncGenerator[None, None]:
    """
    测试开始前懒加载引擎，测试全部结束后释放连接池。
    autouse=True 保证每个测试 session 自动执行。
    """
    # 测试开始——什么都不做，引擎在首次使用时自动连接
    yield
    # 测试全部结束——释放连接池，让 asyncpg 在循环关闭前正常退出
    from app.core.database import engine as db_engine

    await db_engine.dispose()