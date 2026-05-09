"""
Async database session management for high-performance operations.
Provides async SQLAlchemy engine and session factory.
"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from typing import AsyncGenerator

from app.core.config import settings


# Create async SQLAlchemy engine
# Convert postgresql:// to postgresql+asyncpg://
async_database_url = settings.database_url_sync.replace(
    'postgresql://', 'postgresql+asyncpg://'
).replace('psycopg2://', 'postgresql+asyncpg://')

async_engine = create_async_engine(
    async_database_url,
    pool_size=getattr(settings, 'DATABASE_POOL_SIZE', 20),
    max_overflow=getattr(settings, 'DATABASE_MAX_OVERFLOW', 40),
    pool_timeout=getattr(settings, 'DATABASE_POOL_TIMEOUT', 30),
    pool_recycle=getattr(settings, 'DATABASE_POOL_RECYCLE', 3600),
    pool_pre_ping=True,
    echo=settings.DEBUG,
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides an async database session.
    Automatically handles session lifecycle and cleanup.

    Usage:
        @app.get("/items")
        async def read_items(db: AsyncSession = Depends(get_async_db)):
            result = await db.execute(select(Item))
            return result.scalars().all()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
