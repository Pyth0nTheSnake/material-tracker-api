from sqlalchemy import Column, Float, Integer, String
from app.database import Base


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(120), nullable=False)
    unit = Column(String(20), nullable=False)
    quantity = Column(Float, nullable=False, default=0.0)
    location = Column(String(80), nullable=False)