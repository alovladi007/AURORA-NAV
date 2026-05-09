"""
Auth Service - Handles authentication, users, and organizations
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db, init_db
from app.models import User, Organization
from app.schemas import (
    UserCreate,
    UserResponse,
    UserLogin,
    TokenResponse,
    OrganizationCreate,
    OrganizationResponse,
)
from app.core.security import create_access_token, verify_password, get_password_hash
from services.shared.utils import init_event_bus, close_event_bus, get_event_bus
from services.shared.events import UserCreatedEvent, UserLoginEvent, OrganizationCreatedEvent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager"""
    # Startup
    await init_db()
    await init_event_bus(settings.REDIS_URL)
    logger.info("Auth Service started")
    yield
    # Shutdown
    await close_event_bus()
    logger.info("Auth Service stopped")


app = FastAPI(
    title="AURORA-NAV Auth Service",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy", "service": "auth-service"}


@app.post("/api/v1/auth/signup", response_model=UserResponse, status_code=201)
async def signup(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create new user"""
    # Check if user exists
    result = await db.execute(
        select(User).where(User.email == user_data.email)
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Create user
    user = User(
        email=user_data.email,
        full_name=user_data.full_name,
        hashed_password=get_password_hash(user_data.password),
        organization_id=user_data.organization_id,
        role=user_data.role or "user"
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(UserCreatedEvent(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        role=user.role
    ))

    return user


@app.post("/api/v1/auth/login", response_model=TokenResponse)
async def login(
    credentials: UserLogin,
    db: AsyncSession = Depends(get_db)
):
    """User login"""
    # Find user
    result = await db.execute(
        select(User).where(User.email == credentials.email)
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(credentials.password, user.hashed_password):
        # Publish failed login event
        event_bus = await get_event_bus()
        await event_bus.publish(UserLoginEvent(
            user_id=-1,
            ip_address="0.0.0.0",
            user_agent="unknown",
            success=False
        ))

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    # Create access token
    access_token = create_access_token(
        data={"sub": str(user.id), "email": user.email}
    )

    # Publish successful login event
    event_bus = await get_event_bus()
    await event_bus.publish(UserLoginEvent(
        user_id=user.id,
        ip_address="0.0.0.0",
        user_agent="unknown",
        success=True
    ))

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


@app.post("/api/v1/organizations", response_model=OrganizationResponse, status_code=201)
async def create_organization(
    org_data: OrganizationCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create new organization"""
    org = Organization(
        name=org_data.name,
        subscription_tier=org_data.subscription_tier or "free"
    )
    db.add(org)
    await db.commit()
    await db.refresh(org)

    # Publish event
    event_bus = await get_event_bus()
    await event_bus.publish(OrganizationCreatedEvent(
        organization_id=org.id,
        name=org.name,
        subscription_tier=org.subscription_tier
    ))

    return org


@app.get("/api/v1/users/me", response_model=UserResponse)
async def get_current_user(
    db: AsyncSession = Depends(get_db),
    # Add auth dependency here
):
    """Get current user"""
    # Simplified for now - would use JWT token
    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
