"""
SQLAlchemy 模型基类

提供所有表共享的字段：UUID 主键、时间戳、软删除标记。
每个模型只需继承 BaseModel，自动获得 id / created_at / updated_at / is_deleted。
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class BaseModel(Base):
    """
    所有 ORM 模型的抽象基类。

    提供字段：
      id          — UUID 主键，db 端 DEFAULT gen_random_uuid()
      created_at  — 记录创建时间，db 端 DEFAULT NOW()
      updated_at  — 记录更新时间，每次 flush 自动刷新
      is_deleted  — 软删除标记，默认 False
    """

    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
        comment="UUID 主键",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        comment="创建时间",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        comment="更新时间",
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="软删除标记",
    )