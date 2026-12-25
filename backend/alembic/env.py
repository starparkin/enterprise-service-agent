"""
Alembic 迁移环境配置

支持两种模式：
  offline  — 生成纯 SQL 脚本（不连接数据库）
  online   — 直接连接数据库执行迁移
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# ============================================================
# 导入应用模型和配置
# ============================================================
from app.core.config import settings
from app.core.database import Base

# 确保所有 ORM 模型被导入，Base.metadata 包含全部表定义
import app.models  # noqa: F401

# Alembic Config 对象
config = context.config

# 设置日志
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ============================================================
# target_metadata: autogenerate 会扫描此 metadata 中的所有表
# ============================================================
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    offline 模式：生成 SQL 脚本到文件，不连接数据库。

    使用方式：
        alembic revision --autogenerate --sql > migration.sql
    """
    url = settings.DATABASE_URL_SYNC
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    online 模式：直接连接 PostgreSQL 执行 DDL。
    """
    # 把数据库 URL 注入到 Alembic 的配置中
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = settings.DATABASE_URL_SYNC

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,  # 迁移不需要连接池
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # 自动检测列类型变更（可选，生产环境谨慎使用）
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()