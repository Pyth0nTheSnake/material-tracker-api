from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import Base, SessionLocal, engine, get_db

Base.metadata.create_all(bind=engine)


def seed_default_sites() -> None:
    db = SessionLocal()
    try:
        if db.query(models.Site).count() == 0:
            db.add_all(
                [
                    models.Site(name="Central Warehouse", code="WH-MAIN"),
                    models.Site(name="Site A", code="SITE-A"),
                    models.Site(name="Site B", code="SITE-B"),
                ]
            )
            db.commit()
    finally:
        db.close()


seed_default_sites()

app = FastAPI(title="Material Tracker API", version="0.5.0")


def _serialize_material(
    material: models.Material,
    site_stock: models.SiteStock | None = None,
) -> dict:
    qty = site_stock.quantity if site_stock is not None else material.quantity
    reserved = site_stock.reserved if site_stock is not None else 0.0
    return {
        "id": material.id,
        "sku": material.sku,
        "name": material.name,
        "quantity": qty,
        "reserved": reserved,
        "min_quantity": material.min_quantity,
        "unit": material.unit,
        "location": material.location,
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/sites", response_model=list[schemas.SiteResponse])
def list_sites(db: Session = Depends(get_db)) -> list[models.Site]:
    return db.query(models.Site).order_by(models.Site.id.asc()).all()


@app.post("/sites", response_model=schemas.SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site(payload: schemas.SiteCreate, db: Session = Depends(get_db)) -> models.Site:
    site = models.Site(**payload.model_dump())
    db.add(site)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Site with that name or code already exists.",
        )
    db.refresh(site)
    return site


@app.post(
    "/materials",
    response_model=schemas.MaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_material(
    payload: schemas.MaterialCreate,
    db: Session = Depends(get_db),
) -> dict:
    data = payload.model_dump(exclude={"site_id"})
    material = models.Material(**data)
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

    site_stock = None
    target_site_id = payload.site_id
    if target_site_id is None:
        first_site = db.query(models.Site).order_by(models.Site.id.asc()).first()
        if first_site:
            target_site_id = first_site.id

    if target_site_id is not None:
        site = db.query(models.Site).filter(models.Site.id == target_site_id).first()
        if site is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found.")
        site_stock = models.SiteStock(
            site_id=target_site_id,
            material_id=material.id,
            quantity=material.quantity,
            reserved=0.0,
        )
        db.add(site_stock)
        db.commit()
        db.refresh(site_stock)

    return _serialize_material(material, site_stock)


@app.get("/materials", response_model=list[schemas.MaterialResponse])
def list_materials(
    q: str | None = None,
    site_id: int | None = None,
    low_stock: bool = False,
    db: Session = Depends(get_db),
) -> list[dict]:
    query = db.query(models.Material)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            (models.Material.sku.ilike(pattern)) | (models.Material.name.ilike(pattern))
        )

    materials = query.order_by(models.Material.id.asc()).all()
    result: list[dict] = []

    for mat in materials:
        stock_row = None
        if site_id is not None:
            stock_row = (
                db.query(models.SiteStock)
                .filter(
                    models.SiteStock.site_id == site_id,
                    models.SiteStock.material_id == mat.id,
                )
                .first()
            )
            qty = stock_row.quantity if stock_row else 0.0
        else:
            qty = mat.quantity

        if low_stock and qty > mat.min_quantity:
            continue

        row = _serialize_material(mat, stock_row)
        if site_id is not None:
            row["quantity"] = qty
        result.append(row)

    return result


@app.get("/materials/low-stock", response_model=list[schemas.MaterialResponse])
def list_low_stock_materials(
    site_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_materials(site_id=site_id, low_stock=True, db=db)


@app.get("/materials/{material_id}", response_model=schemas.MaterialResponse)
def get_material(
    material_id: int,
    site_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )
    stock_row = None
    if site_id is not None:
        stock_row = (
            db.query(models.SiteStock)
            .filter(
                models.SiteStock.site_id == site_id,
                models.SiteStock.material_id == material.id,
            )
            .first()
        )
    return _serialize_material(material, stock_row)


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
) -> dict:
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
    return _serialize_material(material)


@app.post("/materials/{material_id}/adjust", response_model=schemas.MaterialResponse)
def adjust_material_stock(
    material_id: int,
    payload: schemas.StockAdjustment,
    db: Session = Depends(get_db),
) -> dict:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )

    if payload.site_id is not None:
        site = db.query(models.Site).filter(models.Site.id == payload.site_id).first()
        if site is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found.")

        stock_row = (
            db.query(models.SiteStock)
            .filter(
                models.SiteStock.site_id == payload.site_id,
                models.SiteStock.material_id == material.id,
            )
            .first()
        )
        current_qty = stock_row.quantity if stock_row else 0.0
        new_qty = current_qty + payload.delta
        if new_qty < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient site stock. Current: {current_qty}, requested delta: {payload.delta}.",
            )

        if stock_row is None:
            stock_row = models.SiteStock(
                site_id=payload.site_id,
                material_id=material.id,
                quantity=new_qty,
                reserved=0.0,
            )
            db.add(stock_row)
        else:
            stock_row.quantity = new_qty

        material.quantity = max(0.0, material.quantity + payload.delta)
        movement = models.StockMovement(
            material_id=material.id,
            site_id=payload.site_id,
            delta=payload.delta,
            quantity_after=new_qty,
            reason=payload.reason or f"Site #{payload.site_id} adjustment",
        )
        db.add(movement)
        db.commit()
        db.refresh(material)
        db.refresh(stock_row)
        return _serialize_material(material, stock_row)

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
    return _serialize_material(material)


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    return FileResponse(Path("static/index.html"))
