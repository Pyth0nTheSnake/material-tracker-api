from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import Base, engine, get_db

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Material Tracker API", version="0.4.0")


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
def list_materials(
    q: str | None = None,
    location: str | None = None,
    low_stock: bool = False,
    db: Session = Depends(get_db),
) -> list[models.Material]:
    query = db.query(models.Material)

    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            (models.Material.sku.ilike(pattern)) | (models.Material.name.ilike(pattern))
        )

    if location:
        query = query.filter(models.Material.location.ilike(f"%{location.strip()}%"))

    if low_stock:
        query = query.filter(models.Material.quantity <= models.Material.min_quantity)

    return query.order_by(models.Material.id.asc()).all()


@app.get("/materials/low-stock", response_model=list[schemas.MaterialResponse])
def list_low_stock_materials(
    location: str | None = None,
    db: Session = Depends(get_db),
) -> list[models.Material]:
    query = db.query(models.Material).filter(
        models.Material.quantity <= models.Material.min_quantity
    )

    if location:
        query = query.filter(models.Material.location.ilike(f"%{location.strip()}%"))

    return query.order_by(models.Material.id.asc()).all()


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


@app.get(
    "/materials/{material_id}/movements",
    response_model=list[schemas.StockMovementResponse],
)
def list_material_movements(
    material_id: int,
    db: Session = Depends(get_db),
) -> list[models.StockMovement]:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )

    return (
        db.query(models.StockMovement)
        .filter(models.StockMovement.material_id == material_id)
        .order_by(models.StockMovement.id.desc())
        .all()
    )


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


@app.patch("/materials/{material_id}", response_model=schemas.MaterialResponse)
def update_material(
    material_id: int,
    payload: schemas.MaterialUpdate,
    db: Session = Depends(get_db),
) -> models.Material:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )

    updates = payload.model_dump(exclude_unset=True)

    if "sku" in updates and updates["sku"] != material.sku:
        existing_sku = (
            db.query(models.Material)
            .filter(
                models.Material.sku == updates["sku"],
                models.Material.id != material_id,
            )
            .first()
        )
        if existing_sku is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Material with sku '{updates['sku']}' already exists.",
            )

    old_quantity = material.quantity

    for field, value in updates.items():
        setattr(material, field, value)

    if "quantity" in updates and material.quantity != old_quantity:
        delta = material.quantity - old_quantity
        movement = models.StockMovement(
            material_id=material.id,
            delta=delta,
            quantity_after=material.quantity,
            reason="PATCH update",
        )
        db.add(movement)

    db.commit()
    db.refresh(material)
    return material


@app.post("/materials/{material_id}/adjust", response_model=schemas.MaterialResponse)
def adjust_material_stock(
    material_id: int,
    payload: schemas.StockAdjustment,
    db: Session = Depends(get_db),
) -> models.Material:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )

    new_quantity = material.quantity + payload.delta
    if new_quantity < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient stock. Current: {material.quantity}, requested delta: {payload.delta}.",
        )

    material.quantity = new_quantity
    movement = models.StockMovement(
        material_id=material.id,
        delta=payload.delta,
        quantity_after=new_quantity,
        reason=payload.reason or "Manual adjustment",
    )
    db.add(movement)
    db.commit()
    db.refresh(material)
    return material
