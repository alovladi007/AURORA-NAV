"""
Application configuration using Pydantic Settings.
Loads configuration from environment variables.
"""
from typing import Any, List

from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_comma_separated_list(value: Any) -> List[str]:
    """Parse comma-separated string or list."""
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return []


class Settings(BaseSettings):
    """
    Application settings.
    All values can be overridden via environment variables.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    PROJECT_NAME: str = "AURORA-NAV Enterprise"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Database
    DATABASE_URL: PostgresDsn

    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS - stored as comma-separated string, use cors_origins_list property for list
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3005,http://127.0.0.1:3005"

    @property
    def cors_origins_list(self) -> List[str]:
        """Get CORS origins as a list."""
        return parse_comma_separated_list(self.CORS_ORIGINS)

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    # File Uploads
    MAX_UPLOAD_SIZE_MB: int = 100
    UPLOAD_DIR: str = "/tmp/aurora-nav-uploads"

    # Storage
    STORAGE_BACKEND: str = "local"  # Options: local, s3
    S3_BUCKET: str = ""
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_ENDPOINT_URL: str = ""  # For MinIO or S3-compatible services

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"  # Options: json, text

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 10

    # Database Connection Pool
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 40
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 3600

    # ML Models
    ML_MODELS_DIR: str = "/app/models"
    ML_MODELS_ENABLED: bool = False

    @property
    def database_url_sync(self) -> str:
        """Synchronous database URL with an explicit driver.

        SQLAlchemy 2.1 resolves a bare postgresql:// scheme to the psycopg
        (v3) driver; this project ships psycopg2, so make it explicit.
        """
        url = str(self.DATABASE_URL)
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        return url

    @property
    def database_url_async(self) -> str:
        """Async database URL (asyncpg driver), derived from DATABASE_URL."""
        url = str(self.DATABASE_URL)
        for prefix in ("postgresql+psycopg2://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+asyncpg://" + url[len(prefix):]
        return url


# Global settings instance
settings = Settings()
