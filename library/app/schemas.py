from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class CategoryCreate(CategoryBase):
    pass


class CategoryOut(CategoryBase):
    id: int
    class Config:
        from_attributes = True


class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    sku: str = Field(..., min_length=1, max_length=50)
    category_id: Optional[int] = None
    unit: str = "шт"
    price: int = Field(0, ge=0)
    min_quantity: int = Field(0, ge=0)


class ProductCreate(ProductBase):
    quantity: int = Field(0, ge=0)


class ProductUpdate(ProductBase):
    pass


class ProductOut(ProductBase):
    id: int
    quantity: int
    created_at: datetime
    class Config:
        from_attributes = True


class OperationCreate(BaseModel):
    type: str = Field(..., pattern="^(in|out)$")
    quantity: int = Field(..., gt=0)
    comment: Optional[str] = None


class OperationOut(BaseModel):
    id: int
    product_id: int
    type: str
    quantity: int
    comment: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True


class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderCreate(BaseModel):
    customer: str = Field(..., min_length=1, max_length=200)
    note: Optional[str] = None
    items: List[OrderItemIn] = Field(..., min_length=1)


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    price: int
    subtotal: int
    class Config:
        from_attributes = True


class OrderOut(BaseModel):
    id: int
    number: str
    customer: str
    status: str
    total: int
    note: Optional[str] = None
    created_at: datetime
    items: List[OrderItemOut] = []
    class Config:
        from_attributes = True