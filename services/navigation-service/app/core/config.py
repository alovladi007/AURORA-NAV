"""
Navigation Service Configuration
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://aurora:aurora123@localhost:5432/navigation_db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/1"

    # Service
    SERVICE_NAME: str = "navigation-service"
    SERVICE_PORT: int = 8002

    class Config:
        env_file = ".env"


settings = Settings()
