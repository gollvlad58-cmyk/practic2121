from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship

from app.database import Base


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True, index=True)

    products = relationship("Product", back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    sku = Column(String, nullable=False, unique=True, index=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    unit = Column(String, default="шт")
    price = Column(Integer, default=0)
    quantity = Column(Integer, default=0)
    min_quantity = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    category = relationship("Category", back_populates="products")
    operations = relationship(
        "Operation", back_populates="product", cascade="all, delete-orphan"
    )
    order_items = relationship("OrderItem", back_populates="product")


class Operation(Base):
    """Журнал движений товара. type: 'in' | 'out'."""

    __tablename__ = "operations"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    type = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    product = relationship("Product", back_populates="operations")


class Order(Base):
    """
    Заказ. Статусы:
      new        — новый (создан, ещё не подтверждён)
      confirmed  — подтверждён (товар списан со склада)
      shipped    — отправлен
      done       — выполнен (закрыт)
      cancelled  — отменён (товар возвращён на склад)
    """

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    number = Column(String, nullable=False, unique=True, index=True)
    customer = Column(String, nullable=False)
    status = Column(String, nullable=False, default="new", index=True)
    total = Column(Integer, default=0)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )

    @property
    def is_active(self) -> bool:
        return self.status in ("new", "confirmed", "shipped")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Integer, nullable=False)  # цена на момент оформления

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")

    @property
    def subtotal(self) -> int:
        return self.price * self.quantity