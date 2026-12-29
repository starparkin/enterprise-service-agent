"""
Core — 应用配置（基于 pydantic-settings）

所有配置项集中管理，通过环境变量或 .env 文件注入。
敏感信息（API Key、数据库密码）不入库，只在 .env 中配置。
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置。

    配置优先级（从高到低）：
    1. 系统环境变量
    2. .env 文件
    3. 代码中的默认值
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",  # 忽略未定义的环境变量，防止意外注入
    )

    # ============================================================
    # 应用基础
    # ============================================================
    APP_NAME: str = "Enterprise Service Agent"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"

    # ============================================================
    # 服务
    # ============================================================
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ============================================================
    # CORS（生产环境应限制为前端域名）
    # ============================================================
    CORS_ORIGINS: str = "*"

    # ============================================================
    # PostgreSQL 数据库（后续任务启用）
    # ============================================================
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_NAME: str = "enterprise_service_agent"

    @property
    def DATABASE_URL(self) -> str:
        """异步数据库连接字符串（asyncpg 驱动）。"""
        return (
            f"postgresql+asyncpg://"
            f"{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}"
            f"/{self.DB_NAME}"
        )

    @property
    def DATABASE_URL_SYNC(self) -> str:
        """同步数据库连接字符串（Alembic 迁移用）。"""
        return (
            f"postgresql+psycopg2://"
            f"{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}"
            f"/{self.DB_NAME}"
        )

    # ============================================================
    # Redis（后续阶段启用）
    # ============================================================
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""

    @property
    def REDIS_URL(self) -> str:
        """Redis 连接字符串。"""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    # ============================================================
    # JWT 认证（后续任务启用）
    # ============================================================
    JWT_SECRET_KEY: str = "change-me-in-production-use-urandom"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ============================================================
    # DeepSeek API（后续阶段启用）
    # ============================================================
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # ============================================================
    # Embedding / Rerank（后续阶段启用）
    # ============================================================
    EMBEDDING_MODEL: str = "BAAI/bge-small-zh-v1.5"
    EMBEDDING_DIMENSION: int = 512
    RERANK_MODEL: str = "BAAI/bge-reranker-base"


# ============================================================
# 全局单例
# ============================================================
settings = Settings()