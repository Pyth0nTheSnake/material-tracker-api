from pydantic import BaseModel, ConfigDict, Field


class MaterialCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=120)
    unit: str = Field(..., min_length=1, max_length=20)
    quantity: float = Field(..., ge=0)
    location: str = Field(..., min_length=2, max_length=80)


class MaterialResponse(MaterialCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class MaterialUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    unit: str | None = Field(default=None, min_length=1, max_length=24)
    quantity: float | None = Field(default=None, ge=0)
    location: str | None = Field(default=None, min_length=1, max_length=120)


class StockAdjustment(BaseModel):
    delta: float = Field(..., ne=0, description="Positive to add stock, negative to remove stock")
