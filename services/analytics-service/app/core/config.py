"""
Analytics Service Configuration
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://aurora:aurora123@localhost:5432/analytics_db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/3"

    # Service
    SERVICE_NAME: str = "analytics-service"
    SERVICE_PORT: int = 8004

    class Config:
        env_file = ".env"


settings = Settings()
