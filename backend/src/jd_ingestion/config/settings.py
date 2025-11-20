from pydantic import Field, ConfigDict
from pydantic_settings import BaseSettings
from pathlib import Path
from typing import List
from enum import Enum


class EnvironmentEnum(str, Enum):
    DEVELOPMENT = "development"

    STAGING = "staging"

    PRODUCTION = "production"


class DatabaseSettings(BaseSettings):
    """Database connection settings."""

    url: str = "postgresql+asyncpg://jd_user:jd_password@localhost:5432/jd_ingestion"
    sync_url: str = "postgresql://jd_user:jd_password@localhost:5432/jd_ingestion"
    pool_size: int = 20
    max_overflow: int = 40
    pool_timeout: int = 30
    pool_recycle: int = 3600

    class Config:
        env_prefix = "DATABASE_"


class RedisSettings(BaseSettings):
    """Redis connection settings."""

    url: str = "redis://localhost:6379/0"
    max_connections: int = 100
    retry_on_timeout: bool = True
    socket_keepalive: bool = True
    socket_keepalive_options: dict = {}
    connection_pool_kwargs: dict = {}

    class Config:
        env_prefix = "REDIS_"


class OpenAISettings(BaseSettings):
    """OpenAI API settings."""

    api_key: str = ""
    organization: str = ""
    max_retries: int = 3
    timeout: int = 60
    request_timeout: int = 60
    rate_limit_per_minute: int = 1000
    cost_tracking_enabled: bool = True

    class Config:
        env_prefix = "OPENAI_"


class CelerySettings(BaseSettings):
    """Celery worker and broker settings."""

    broker_url: str = "redis://localhost:6379/0"
    result_backend: str = "redis://localhost:6379/0"
    task_always_eager: bool = False
    task_eager_propagates: bool = True
    worker_concurrency: int = 4
    worker_max_tasks_per_child: int = 1000
    worker_max_memory_per_child: int = 200000  # 200MB in KB
    task_soft_time_limit: int = 300
    task_time_limit: int = 600
    task_max_retries: int = 3
    task_default_retry_delay: int = 60
    result_expires: int = 3600
    worker_prefetch_multiplier: int = 1
    task_acks_late: bool = True
    task_reject_on_worker_lost: bool = True
    broker_connection_retry_on_startup: bool = True
    broker_connection_retry: bool = True
    broker_connection_max_retries: int = 10
    worker_disable_rate_limits: bool = False
    task_compression: str = "gzip"
    result_compression: str = "gzip"
    task_serializer: str = "json"
    result_serializer: str = "json"
    accept_content: str = "json"

    class Config:
        env_prefix = "CELERY_"


class LightcastSettings(BaseSettings):
    """Lightcast API settings."""

    client_id: str = ""
    client_secret: str = ""
    scope: str = "emsi_open"
    api_base_url: str = "https://auth.emsicloud.com"
    token_cache_ttl: int = 3600
    request_timeout: int = 30
    max_retries: int = 3

    class Config:
        env_prefix = "LIGHTCAST_"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = ConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # Environment Configuration
    environment: str = "development"  # development, staging, production

    # Nested Settings
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    celery: CelerySettings = Field(default_factory=CelerySettings)
    lightcast: LightcastSettings = Field(default_factory=LightcastSettings)

    # Application Settings
    debug: bool = False
    log_level: str = "INFO"
    secret_key: str = ""

    # Security Settings
    cors_allowed_origins: str = "http://localhost:3000,http://localhost:3001,http://localhost:3002,http://localhost:3003,http://localhost:3004"
    cors_allow_credentials: bool = True
    allowed_hosts: str = "localhost,127.0.0.1"

    # File Processing
    max_file_size_mb: int = 50
    supported_extensions: str = ".txt,.doc,.docx,.pdf,.md"  # Comma-separated string
    data_dir: str = "./data"

    # Embedding Settings
    embedding_model: str = "text-embedding-ada-002"
    chunk_size: int = 512
    chunk_overlap: int = 50

    # Retry Settings
    RETRY_MAX_RETRIES: int = 3
    RETRY_BASE_DELAY: float = 0.5

    # API Settings
    API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""

    # Network binding configuration
    api_host: str = "0.0.0.0"  # nosec B104 - Required for container deployment
    api_port: int = 8000
    api_workers: int = 2  # Optimized for ≤100 concurrent users

    @property
    def supported_extensions_list(self) -> List[str]:
        """Convert comma-separated extensions string to list."""
        return [ext.strip() for ext in self.supported_extensions.split(",")]

    @property
    def data_path(self) -> Path:
        """Convert data_dir string to Path object."""
        return Path(self.data_dir)

    @property
    def database_url(self) -> str:
        """Get the async database URL."""
        return self.database.url

    @property
    def database_sync_url(self) -> str:
        """Get the sync database URL."""
        return self.database.sync_url

    @property
    def redis_url(self) -> str:
        """Get the Redis URL."""
        return self.redis.url

    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == EnvironmentEnum.PRODUCTION

    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment == EnvironmentEnum.DEVELOPMENT

    @property
    def is_staging(self) -> bool:
        """Check if running in staging environment."""
        return self.environment == EnvironmentEnum.STAGING

    @property
    def celery_broker_url_final(self) -> str:
        """Get the final Celery broker URL, defaulting to redis_url."""
        return self.celery.broker_url or self.redis.url

    @property
    def celery_result_backend_final(self) -> str:
        """Get the final Celery result backend URL, defaulting to redis_url."""
        return self.celery.result_backend or self.redis.url

    @property
    def cors_allowed_origins_list(self) -> List[str]:
        """Convert comma-separated CORS origins string to list."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",")]

    @property
    def allowed_hosts_list(self) -> List[str]:
        """Convert comma-separated allowed hosts string to list."""
        return [host.strip() for host in self.allowed_hosts.split(",")]

    @property
    def celery_accept_content_list(self) -> List[str]:
        """Convert comma-separated accept content string to list."""
        return [content.strip() for content in self.celery.accept_content.split(",")]

    def model_post_init(self, __context) -> None:
        """Validate security requirements for production environment."""
        if self.is_production:
            errors = []
            # Validate database credentials
            if (
                not self.database.url
                or "localhost" in self.database.url
                or "jd_password" in self.database.url
            ):
                errors.append(
                    "Production requires secure DATABASE_URL (not localhost defaults)"
                )
            if (
                not self.database.sync_url
                or "localhost" in self.database.sync_url
                or "jd_password" in self.database.sync_url
            ):
                errors.append(
                    "Production requires secure DATABASE_SYNC_URL (not localhost defaults)"
                )
            # Validate secret key
            if (
                not self.secret_key
                or self.secret_key == "default-secret-key-change-in-production"
            ):
                errors.append(
                    "Production requires custom SECRET_KEY environment variable"
                )
            # Validate OpenAI API Key
            if not self.openai.api_key:
                errors.append("Production requires OPENAI_API_KEY environment variable")
            # Validate CORS
            if not self.cors_allowed_origins or any(
                "localhost" in origin for origin in self.cors_allowed_origins_list
            ):
                errors.append(
                    "Production CORS_ALLOWED_ORIGINS must not include localhost and must be set"
                )
            # Raise all validation errors
            if errors:
                error_msg = "\n".join(f"  - {err}" for err in errors)
                raise RuntimeError(
                    f"Production environment validation failed:\n{error_msg}\n\n"
                    "Set required environment variables in .env or system environment."
                )


settings = Settings()
