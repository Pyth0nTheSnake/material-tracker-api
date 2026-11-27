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