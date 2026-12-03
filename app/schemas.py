from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class MaterialBase(BaseModel):
    sku: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    quantity: float = Field(default=0.0, ge=0)
    min_quantity: float = Field(default=0.0, ge=0)
    unit: str = Field(..., min_length=1, max_length=50)
    location: str | None = Field(default=None, max_length=100)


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


class StockMovementResponse(BaseModel):
    id: int
    material_id: int
    delta: float
    quantity_after: float
    reason: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class MaterialResponse(MaterialBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
