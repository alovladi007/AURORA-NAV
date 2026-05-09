"""
Simulation Service Configuration
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://aurora:aurora123@localhost:5432/simulation_db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/2"

    # Service
    SERVICE_NAME: str = "simulation-service"
    SERVICE_PORT: int = 8003

    class Config:
        env_file = ".env"


settings = Settings()
