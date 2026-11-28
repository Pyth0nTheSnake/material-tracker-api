from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import Base, engine, get_db

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Material Tracker API", version="0.2.0")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/materials",
    response_model=schemas.MaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_material(
    payload: schemas.MaterialCreate,
    db: Session = Depends(get_db),
) -> models.Material:
    material = models.Material(**payload.model_dump())
    db.add(material)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Material with sku '{payload.sku}' already exists.",
        )
    db.refresh(material)
    return material


@app.get("/materials", response_model=list[schemas.MaterialResponse])
def list_materials(db: Session = Depends(get_db)) -> list[models.Material]:
    return db.query(models.Material).all()


@app.get("/materials/{material_id}", response_model=schemas.MaterialResponse)
def get_material(
    material_id: int,
    db: Session = Depends(get_db),
) -> models.Material:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )
    return material


@app.delete(
    "/materials/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_material(
    material_id: int,
    db: Session = Depends(get_db),
) -> None:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )
    db.delete(material)
    db.commit()