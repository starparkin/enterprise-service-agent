"""
测试 — 数据库迁移验证：确认 19 张表在 PostgreSQL 中真实存在

要求：已执行 alembic upgrade head 且 docker-compose up -d
"""

import pytest
from sqlalchemy import text

from app.core.database import AsyncSessionLocal


ALL_TABLES = [
    "users", "products", "return_policies", "orders", "order_items",
    "logistics", "tickets", "ticket_records", "refund_requests", "approval_tasks",
    "knowledge_bases", "documents", "document_chunks",
    "agent_runs", "tool_calls",
    "conversations", "messages",
    "evaluation_cases", "evaluation_results",
]


@pytest.mark.asyncio
async def test_all_tables_exist_in_postgres():
    """迁移后 19 张表全部存在于 PostgreSQL 中。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        db_tables = {row[0] for row in result.fetchall()}

    missing = set(ALL_TABLES) - db_tables
    assert not missing, (
        f"数据库中缺少 {len(missing)} 张表，请执行 alembic upgrade head。"
        f"\n缺失的表: {missing}"
    )


@pytest.mark.asyncio
async def test_alembic_version_table_exists():
    """alembic_version 表存在，记录当前迁移版本。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT version_num FROM alembic_version")
        )
        row = result.fetchone()
    assert row is not None, "alembic_version 表无记录，迁移未执行"
    assert len(row[0]) > 0, "version_num 不应为空"


@pytest.mark.asyncio
async def test_users_table_has_sample_columns():
    """users 表列存在且类型正确。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = 'users'
                ORDER BY ordinal_position
            """)
        )
        cols = {row[0]: row[1] for row in result.fetchall()}

    # 核心列必须存在
    for col in ["id", "username", "hashed_password", "role", "is_active", "created_at"]:
        assert col in cols, f"users 表缺少 {col} 列"

    # UUID 类型
    assert "uuid" in cols.get("id", ""), f"users.id 类型应为 uuid，实际: {cols.get('id')}"


@pytest.mark.asyncio
async def test_no_orphan_tables():
    """数据库中不存在 Alembic 迁移范围外的多余表。"""
    excluded = {
        "alembic_version",       # Alembic 自身的版本表
        "checkpoint_blobs",      # LangGraph PostgresSaver
        "checkpoints",           # LangGraph PostgresSaver
        "checkpoint_migrations", # LangGraph PostgresSaver
        "checkpoint_writes",     # LangGraph PostgresSaver
    }
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        db_tables = {row[0] for row in result.fetchall()}

    extra = db_tables - set(ALL_TABLES) - excluded
    assert not extra, f"数据库中存在未预期的表: {extra}"