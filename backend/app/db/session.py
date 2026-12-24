"""
Database session management.
Provides SQLAlchemy engine and session factory.
"""
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import settings

# Create SQLAlchemy engine with connection pooling
engine = create_engine(
    settings.database_url_sync,
    pool_size=getattr(settings, 'DATABASE_POOL_SIZE', 20),  # Base pool size
    max_overflow=getattr(settings, 'DATABASE_MAX_OVERFLOW', 40),  # Additional connections
    pool_timeout=getattr(settings, 'DATABASE_POOL_TIMEOUT', 30),  # Connection timeout
    pool_recycle=getattr(settings, 'DATABASE_POOL_RECYCLE', 3600),  # Recycle hourly
    pool_pre_ping=True,  # Verify connections before using them
    echo=settings.DEBUG,  # Log SQL statements in debug mode
)

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for declarative models
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a database session.
    Automatically handles session lifecycle and cleanup.

    Usage:
        @app.get("/items")
        def read_items(db: Session = Depends(get_db)):
            return db.query(Item).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
