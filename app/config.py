"""
应用配置管理
使用Pydantic进行配置验证和环境变量管理
"""

from typing import Optional, List

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):  # type: ignore
    """应用设置"""

    # 数据库配置
    DATABASE_URL: str = Field(
        default="sqlite:///./prompts.db",
        description="数据库连接URL，支持SQLite和PostgreSQL",
    )
    database_echo: bool = False

    # PostgreSQL配置（当database_type为postgresql时使用）
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = ""
    postgres_db: str = "prompts"

    # Redis配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: Optional[str] = None

    # 日志配置
    log_level: str = "INFO"
    log_file: str = "logs/app.log"
    log_rotation: str = "10 MB"
    log_retention: str = "30 days"

    # API配置
    api_title: str = "Prompt Management API"
    api_version: str = "1.0.0"
    api_description: str = "提示词管理系统API"

    # 安全配置
    secret_key: str = "your-secret-key-here"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # 嵌入配置
    embedding_provider: str = "ollama"  # "ollama", "openai", "huggingface"
    embedding_model: str = "nomic-embed-text"
    embedding_dimension: int = 768

    # Ollama配置
    ollama_base_url: str = "http://localhost:11434"

    # OpenAI配置
    openai_api_key: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"

    # 缓存配置
    cache_ttl: int = 3600  # 缓存过期时间（秒）
    enable_cache: bool = True

    # 分页配置
    default_page_size: int = 20
    max_page_size: int = 100

    # 开发配置
    debug: bool = False
    reload: bool = False
    environment: str = "development"

    # 数据库连接池配置
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 3600

    # CORS配置
    cors_origins: List[str] = ["*"]
    cors_methods: List[str] = ["*"]
    cors_headers: List[str] = ["*"]

    # 文件上传配置
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    allowed_file_types: List[str] = [".txt", ".md", ".json"]

    # 监控配置
    enable_metrics: bool = True
    metrics_port: int = 8001

    # 备份配置
    backup_enabled: bool = True
    backup_interval: int = 24  # 小时
    backup_retention: int = 30  # 天
    backup_path: str = "backups/"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @property
    def database_url(self) -> str:
        """获取数据库连接URL"""
        return self.DATABASE_URL

    def get_postgres_url(self) -> str:
        """构建PostgreSQL连接URL"""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


# 全局设置实例
settings = Settings()
