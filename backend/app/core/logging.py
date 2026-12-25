"""
Core — 结构化日志配置（structlog）

在整个应用中通过 `structlog.get_logger(__name__)` 获取 logger。
所有日志自动带上 timestamp、level、module 等信息。

DEBUG 模式 → 控制台彩色输出（开发友好）
非 DEBUG 模式 → JSON 格式输出（生产环境日志收集）
"""

import logging
import structlog

from app.core.config import settings


def setup_logging() -> None:
    """初始化 structlog，替换标准 logging 处理器。"""
    _configure(debug=settings.DEBUG, level=settings.LOG_LEVEL)


def _configure(debug: bool = True, level: str = "INFO") -> None:
    """内部配置函数，test 中可绕过 settings 直接调用。"""

    logging.basicConfig(
        format="%(message)s",
        stream=None,
        level=level,
        force=True,
    )

    shared_processors: list = [
        structlog.stdlib.add_log_level_name,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=False),
        structlog.dev.set_exc_info,
    ]

    if debug:
        structlog.configure(
            processors=shared_processors + [
                structlog.dev.ConsoleRenderer(colors=True, pad_event=25),
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
    else:
        structlog.configure(
            processors=shared_processors + [
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(),
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """
    获取结构化 logger。

    用法：
        from app.core.logging import get_logger
        logger = get_logger(__name__)
        logger.info("user_created", user_id=user.id)
    """
    return structlog.get_logger(name)