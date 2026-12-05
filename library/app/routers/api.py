from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/products", response_model=list[schemas.ProductOut])
def list_products(q: str | None = None, category_id: int | None = None, db: Session = Depends(get_db)):
    return crud.get_products(db, q=q, category_id=category_id)


@router.get("/products/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    return crud.get_product(db, product_id)


@router.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(status_filter: str = "all", db: Session = Depends(get_db)):
    return crud.get_orders(db, status_filter=status_filter)