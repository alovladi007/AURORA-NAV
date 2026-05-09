"""
Auth Service Schemas
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr
    full_name: str


class UserCreate(UserBase):
    password: str = Field(..., min_length=8)
    organization_id: int
    role: Optional[str] = "user"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(UserBase):
    id: int
    role: str
    is_active: bool
    organization_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse


class OrganizationBase(BaseModel):
    name: str


class OrganizationCreate(OrganizationBase):
    subscription_tier: Optional[str] = "free"


class OrganizationResponse(OrganizationBase):
    id: int
    subscription_tier: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True
