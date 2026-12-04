import hashlib
import hmac
import os
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import Base, SessionLocal, engine, get_db

Base.metadata.create_all(bind=engine)

SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-material-tracker-secret-key-change-me")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(candidate, digest)


def make_token(user_id: int) -> str:
    sig = hmac.new(SECRET_KEY.encode("utf-8"), str(user_id).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{user_id}.{sig}"


def parse_token(token: str) -> int | None:
    try:
        raw_id, sig = token.split(".", 1)
        user_id = int(raw_id)
    except (ValueError, TypeError):
        return None
    expected = make_token(user_id)
    if not hmac.compare_digest(token, expected):
        return None
    return user_id


def seed_defaults() -> None:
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

        if db.query(models.User).filter(models.User.role == "admin").count() == 0:
            admin = models.User(
                username="admin",
                full_name="Jovan (Admin)",
                password_hash=hash_password("admin123"),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.commit()
    finally:
        db.close()


seed_defaults()

app = FastAPI(title="Material Tracker API", version="0.6.0")


def _get_user_site_ids(db: Session, user: models.User) -> list[int]:
    if user.role == "admin":
        return [s.id for s in db.query(models.Site).order_by(models.Site.id.asc()).all()]
    rows = db.query(models.UserSite).filter(models.UserSite.user_id == user.id).all()
    return [r.site_id for r in rows]


def _serialize_user(db: Session, user: models.User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "site_ids": _get_user_site_ids(db, user),
    }


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> models.User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    user_id = parse_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token.",
        )
    user = db.query(models.User).filter(models.User.id == user_id, models.User.is_active == True).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )
    return user


def require_admin(current_user: models.User = Depends(get_current_user)) -> models.User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )
    return current_user


def _enforce_site_access(db: Session, user: models.User, site_id: int | None) -> list[int]:
    allowed_ids = _get_user_site_ids(db, user)
    if user.role == "admin":
        if site_id is not None and site_id not in allowed_ids:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found.")
        return allowed_ids

    if not allowed_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No sites assigned to your worker account. Ask an admin to assign a site.",
        )
    if site_id is not None and site_id not in allowed_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this site.",
        )
    return allowed_ids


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


@app.post("/auth/login", response_model=schemas.AuthResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)) -> dict:
    user = (
        db.query(models.User)
        .filter(models.User.username == payload.username.strip())
        .first()
    )
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    return {
        "token": make_token(user.id),
        "user": _serialize_user(db, user),
    }


@app.get("/auth/me", response_model=schemas.UserResponse)
def get_me(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return _serialize_user(db, current_user)


@app.get("/users", response_model=list[schemas.UserResponse])
def list_users(
    _: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    users = db.query(models.User).order_by(models.User.id.asc()).all()
    return [_serialize_user(db, u) for u in users]


@app.post("/users", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: schemas.UserCreate,
    _: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = models.User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists.",
        )
    db.refresh(user)

    if payload.role == "worker" and payload.site_ids:
        valid_sites = db.query(models.Site.id).filter(models.Site.id.in_(payload.site_ids)).all()
        for (sid,) in valid_sites:
            db.add(models.UserSite(user_id=user.id, site_id=sid))
        db.commit()

    return _serialize_user(db, user)


@app.put("/users/{user_id}/sites", response_model=schemas.UserResponse)
def set_user_sites(
    user_id: int,
    payload: schemas.UserSitesUpdate,
    _: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    db.query(models.UserSite).filter(models.UserSite.user_id == user.id).delete()
    if payload.site_ids:
        valid_sites = db.query(models.Site.id).filter(models.Site.id.in_(payload.site_ids)).all()
        for (sid,) in valid_sites:
            db.add(models.UserSite(user_id=user.id, site_id=sid))
    db.commit()
    return _serialize_user(db, user)


@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    current_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own active admin account.",
        )
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    db.delete(user)
    db.commit()


@app.get("/sites", response_model=list[schemas.SiteResponse])
def list_sites(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[models.Site]:
    if current_user.role == "admin":
        return db.query(models.Site).order_by(models.Site.id.asc()).all()
    allowed_ids = _get_user_site_ids(db, current_user)
    if not allowed_ids:
        return []
    return (
        db.query(models.Site)
        .filter(models.Site.id.in_(allowed_ids))
        .order_by(models.Site.id.asc())
        .all()
    )


@app.post("/sites", response_model=schemas.SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site(
    payload: schemas.SiteCreate,
    _: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> models.Site:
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
    _: models.User = Depends(require_admin),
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
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    allowed_ids = _enforce_site_access(db, current_user, site_id)
    effective_site_id = site_id
    if current_user.role != "admin" and effective_site_id is None:
        effective_site_id = allowed_ids[0]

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
        if effective_site_id is not None:
            stock_row = (
                db.query(models.SiteStock)
                .filter(
                    models.SiteStock.site_id == effective_site_id,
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
        if effective_site_id is not None:
            row["quantity"] = qty
        result.append(row)

    return result


@app.get("/materials/low-stock", response_model=list[schemas.MaterialResponse])
def list_low_stock_materials(
    site_id: int | None = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_materials(site_id=site_id, low_stock=True, current_user=current_user, db=db)


@app.get("/materials/{material_id}", response_model=schemas.MaterialResponse)
def get_material(
    material_id: int,
    site_id: int | None = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    allowed_ids = _enforce_site_access(db, current_user, site_id)
    effective_site_id = site_id if site_id is not None else (allowed_ids[0] if current_user.role != "admin" else None)

    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )
    stock_row = None
    if effective_site_id is not None:
        stock_row = (
            db.query(models.SiteStock)
            .filter(
                models.SiteStock.site_id == effective_site_id,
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
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[models.StockMovement]:
    material = db.query(models.Material).filter(models.Material.id == material_id).first()
    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Material with id {material_id} not found.",
        )

    query = db.query(models.StockMovement).filter(models.StockMovement.material_id == material_id)
    if current_user.role != "admin":
        allowed_ids = _get_user_site_ids(db, current_user)
        if not allowed_ids:
            return []
        query = query.filter(models.StockMovement.site_id.in_(allowed_ids))

    return query.order_by(models.StockMovement.id.desc()).all()


@app.delete(
    "/materials/{material_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_material(
    material_id: int,
    _: models.User = Depends(require_admin),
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
    _: models.User = Depends(require_admin),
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
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can directly adjust stock. Workers move stock via Transfers.",
        )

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
