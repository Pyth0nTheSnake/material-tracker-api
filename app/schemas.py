from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=100)
    full_name: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=4, max_length=200)
    role: Literal["admin", "worker"] = "worker"
    site_ids: list[int] = Field(default_factory=list)


class UserSitesUpdate(BaseModel):
    site_ids: list[int] = Field(default_factory=list)


class UserResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    site_ids: list[int] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    token: str
    user: UserResponse


class SiteCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    code: str = Field(..., min_length=1, max_length=50)


class SiteResponse(SiteCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class MaterialBase(BaseModel):
    sku: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    quantity: float = Field(default=0.0, ge=0)
    min_quantity: float = Field(default=0.0, ge=0)
    unit: str = Field(..., min_length=1, max_length=50)
    location: str | None = Field(default=None, max_length=100)
    site_id: int | None = None


class MaterialCreate(MaterialBase):
    pass


class MaterialUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    quantity: float | None = Field(default=None, ge=0)
    min_quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=50)
    location: str | None = Field(default=None, max_length=100)


class StockAdjustment(BaseModel):
    delta: float = Field(..., ne=0)
    reason: str | None = Field(default=None, max_length=200)
    site_id: int | None = None


class StockMovementResponse(BaseModel):
    id: int
    material_id: int
    site_id: int | None
    delta: float
    quantity_after: float
    reason: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class MaterialResponse(BaseModel):
    id: int
    sku: str
    name: str
    quantity: float
    reserved: float = 0.0
    min_quantity: float
    unit: str
    location: str | None = None
    model_config = ConfigDict(from_attributes=True)
