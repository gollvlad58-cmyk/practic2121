from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas


# ---------- Категории ----------
def get_categories(db: Session):
    return db.query(models.Category).order_by(models.Category.name).all()


def create_category(db: Session, data: schemas.CategoryCreate):
    cat = models.Category(name=data.name)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


# ---------- Товары ----------
def get_products(
    db: Session,
    q: str | None = None,
    category_id: int | None = None,
    low_only: bool = False,
):
    query = db.query(models.Product)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            (func.lower(models.Product.name).like(like))
            | (func.lower(models.Product.sku).like(like))
        )
    if category_id:
        query = query.filter(models.Product.category_id == category_id)
    if low_only:
        query = query.filter(models.Product.quantity <= models.Product.min_quantity)
    return query.order_by(models.Product.name).all()


def get_product(db: Session, product_id: int):
    return db.query(models.Product).filter(models.Product.id == product_id).first()


def create_product(db: Session, data: schemas.ProductCreate):
    product = models.Product(
        name=data.name,
        sku=data.sku,
        category_id=data.category_id,
        unit=data.unit,
        price=data.price,
        quantity=data.quantity,
        min_quantity=data.min_quantity,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    if data.quantity > 0:
        db.add(
            models.Operation(
                product_id=product.id,
                type="in",
                quantity=data.quantity,
                comment="Начальный остаток",
            )
        )
        db.commit()
    return product


def update_product(db: Session, product_id: int, data: schemas.ProductUpdate):
    product = get_product(db, product_id)
    if not product:
        return None
    for field, value in data.model_dump().items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


def delete_product(db: Session, product_id: int):
    product = get_product(db, product_id)
    if not product:
        return False
    db.delete(product)
    db.commit()
    return True


# ---------- Операции ----------
def create_operation(db: Session, product_id: int, data: schemas.OperationCreate):
    product = get_product(db, product_id)
    if not product:
        raise ValueError("Товар не найден")
    if data.type == "out" and product.quantity < data.quantity:
        raise ValueError(
            f"Недостаточно товара: на складе {product.quantity}, запрошено {data.quantity}"
        )
    if data.type == "in":
        product.quantity += data.quantity
    else:
        product.quantity -= data.quantity
    op = models.Operation(
        product_id=product_id,
        type=data.type,
        quantity=data.quantity,
        comment=data.comment,
    )
    db.add(op)
    db.commit()
    db.refresh(op)
    return op


def get_operations(db: Session, product_id: int | None = None, limit: int = 100):
    query = db.query(models.Operation)
    if product_id:
        query = query.filter(models.Operation.product_id == product_id)
    return query.order_by(models.Operation.created_at.desc()).limit(limit).all()


# ---------- Отчёты ----------
def get_stats(db: Session):
    total_products = db.query(func.count(models.Product.id)).scalar() or 0
    total_quantity = (
        db.query(func.coalesce(func.sum(models.Product.quantity), 0)).scalar() or 0
    )
    total_value = (
        db.query(
            func.coalesce(func.sum(models.Product.quantity * models.Product.price), 0)
        ).scalar()
        or 0
    )
    low_stock = (
        db.query(models.Product)
        .filter(models.Product.quantity <= models.Product.min_quantity)
        .order_by(models.Product.quantity)
        .all()
    )
    return {
        "total_products": total_products,
        "total_quantity": total_quantity,
        "total_value": total_value,
        "low_stock": low_stock,
    }


# ---------- Заказы ----------
def _next_order_number(db: Session) -> str:
    count = db.query(func.count(models.Order.id)).scalar() or 0
    return f"ORD-{count + 1:04d}"


def get_orders(db: Session, status_filter: str = "all", q: str | None = None):
    """status_filter: all | active | closed | new | confirmed | shipped | done | cancelled"""
    query = db.query(models.Order)
    if status_filter == "active":
        query = query.filter(models.Order.status.in_(["new", "confirmed", "shipped"]))
    elif status_filter == "closed":
        query = query.filter(models.Order.status.in_(["done", "cancelled"]))
    elif status_filter in ("new", "confirmed", "shipped", "done", "cancelled"):
        query = query.filter(models.Order.status == status_filter)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            (func.lower(models.Order.number).like(like))
            | (func.lower(models.Order.customer).like(like))
        )
    return query.order_by(models.Order.created_at.desc()).all()


def get_order(db: Session, order_id: int):
    return db.query(models.Order).filter(models.Order.id == order_id).first()


def create_order(db: Session, data: schemas.OrderCreate):
    # проверяем остатки до создания
    items = []
    for it in data.items:
        product = get_product(db, it.product_id)
        if not product:
            raise ValueError(f"Товар id={it.product_id} не найден")
        if product.quantity < it.quantity:
            raise ValueError(
                f"«{product.name}»: на складе {product.quantity}, запрошено {it.quantity}"
            )
        items.append((product, it.quantity))

    order = models.Order(
        number=_next_order_number(db),
        customer=data.customer,
        status="new",
        total=0,
        note=data.note,
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    total = 0
    for product, qty in items:
        db.add(
            models.OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=qty,
                price=product.price,
            )
        )
        total += product.price * qty
    order.total = total
    db.commit()
    db.refresh(order)
    return order


def _return_items_to_stock(db: Session, order: models.Order, comment: str):
    """Вернуть товары заказа на склад (при отмене подтверждённого заказа)."""
    for item in order.items:
        product = item.product
        product.quantity += item.quantity
        db.add(
            models.Operation(
                product_id=product.id,
                type="in",
                quantity=item.quantity,
                comment=f"Возврат по заказу {order.number} ({comment})",
            )
        )


def _write_off_items(db: Session, order: models.Order):
    """Списать товары со склада (при подтверждении заказа)."""
    for item in order.items:
        product = item.product
        if product.quantity < item.quantity:
            raise ValueError(
                f"«{product.name}»: на складе {product.quantity}, нужно {item.quantity}"
            )
    for item in order.items:
        product = item.product
        product.quantity -= item.quantity
        db.add(
            models.Operation(
                product_id=product.id,
                type="out",
                quantity=item.quantity,
                comment=f"Списание по заказу {order.number}",
            )
        )


def change_order_status(db: Session, order_id: int, new_status: str):
    order = get_order(db, order_id)
    if not order:
        raise ValueError("Заказ не найден")

    allowed = {
        "new": {"confirmed", "cancelled"},
        "confirmed": {"shipped", "cancelled"},
        "shipped": {"done"},
        "done": set(),
        "cancelled": set(),
    }
    if new_status not in allowed.get(order.status, set()):
        raise ValueError(
            f"Нельзя перевести заказ из «{order.status}» в «{new_status}»"
        )

    if new_status == "confirmed":
        _write_off_items(db, order)
    elif new_status == "cancelled" and order.status == "confirmed":
        _return_items_to_stock(db, order, "отмена")

    order.status = new_status
    order.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(order)
    return order


def dashboard_data(db: Session):
    total_products = db.query(func.count(models.Product.id)).scalar() or 0
    total_orders = db.query(func.count(models.Order.id)).scalar() or 0
    active_orders = (
        db.query(func.count(models.Order.id))
        .filter(models.Order.status.in_(["new", "confirmed", "shipped"]))
        .scalar()
        or 0
    )
    new_orders = (
        db.query(func.count(models.Order.id))
        .filter(models.Order.status == "new")
        .scalar()
        or 0
    )
    revenue = (
        db.query(func.coalesce(func.sum(models.Order.total), 0))
        .filter(models.Order.status.in_(["confirmed", "shipped", "done"]))
        .scalar()
        or 0
    )
    low_stock = (
        db.query(models.Product)
        .filter(models.Product.quantity <= models.Product.min_quantity)
        .order_by(models.Product.quantity)
        .limit(5)
        .all()
    )
    recent_orders = (
        db.query(models.Order).order_by(models.Order.created_at.desc()).limit(5).all()
    )
    return {
        "total_products": total_products,
        "total_orders": total_orders,
        "active_orders": active_orders,
        "new_orders": new_orders,
        "revenue": revenue,
        "low_stock": low_stock,
        "recent_orders": recent_orders,
    }


# ---------- Стартовые данные ----------
SEED_CATEGORIES = ["Электроника", "Аксессуары", "Канцелярия", "Мебель", "Продукты", "Бытовая химия"]

SEED_PRODUCTS = [
    # (name, sku, category, unit, price, quantity, min_quantity)
    ("Ноутбук Lenovo IdeaPad", "NB-001", "Электроника", "шт", 55000, 12, 3),
    ("Ноутбук HP Pavilion", "NB-002", "Электроника", "шт", 62000, 6, 2),
    ("Мышь Logitech M185", "MS-003", "Электроника", "шт", 1500, 40, 10),
    ("Мышь беспроводная Xiaomi", "MS-004", "Электроника", "шт", 1800, 22, 8),
    ("Клавиатура Defender", "KB-005", "Электроника", "шт", 2200, 25, 8),
    ("Клавиатура Logitech K380", "KB-006", "Электроника", "шт", 3500, 14, 5),
    ("Монитор Samsung 24\"", "MN-007", "Электроника", "шт", 18000, 7, 3),
    ("Монитор LG 27\"", "MN-008", "Электроника", "шт", 24000, 4, 2),
    ("Наушники Sony", "AU-009", "Электроника", "шт", 8900, 18, 5),
    ("Колонка JBL Go", "AU-010", "Электроника", "шт", 4200, 11, 4),
    ("Кабель HDMI 2м", "CB-011", "Аксессуары", "шт", 450, 100, 20),
    ("Кабель USB-C 1м", "CB-012", "Аксессуары", "шт", 350, 80, 20),
    ("Переходник USB-C → HDMI", "CB-013", "Аксессуары", "шт", 1200, 30, 10),
    ("Сумка для ноутбука 15\"", "BG-014", "Аксессуары", "шт", 2800, 16, 5),
    ("Бумага А4 500л", "PP-015", "Канцелярия", "уп", 320, 60, 15),
    ("Ручка шариковая синяя", "PN-016", "Канцелярия", "шт", 25, 500, 100),
    ("Ручка гелевая чёрная", "PN-017", "Канцелярия", "шт", 40, 350, 80),
    ("Папка-регистратор", "FL-018", "Канцелярия", "шт", 180, 45, 10),
    ("Скоросшиватель пластик", "FL-019", "Канцелярия", "шт", 90, 120, 30),
    ("Блокнот А5 клетка", "NB-020", "Канцелярия", "шт", 150, 70, 20),
    ("Стол офисный", "TB-021", "Мебель", "шт", 7500, 5, 2),
    ("Стул офисный", "CH-022", "Мебель", "шт", 4200, 8, 3),
    ("Кресло руководителя", "CH-023", "Мебель", "шт", 12000, 3, 1),
    ("Шкаф для документов", "TB-024", "Мебель", "шт", 9800, 2, 1),
    ("Кофе зерновой 1кг", "CF-025", "Продукты", "кг", 1200, 15, 5),
    ("Чай чёрный 100 пак.", "TE-026", "Продукты", "уп", 380, 30, 10),
    ("Сахар 1кг", "SG-027", "Продукты", "кг", 80, 50, 15),
    ("Вода питьевая 19л", "WT-028", "Продукты", "бут", 320, 12, 4),
    ("Средство для мытья пола", "CL-029", "Бытовая химия", "шт", 280, 24, 8),
    ("Мешки для мусора 60л", "CL-030", "Бытовая химия", "уп", 150, 40, 12),
]


def seed_data(db: Session):
    if db.query(models.Product).count() > 0:
        return 0

    cats = {}
    for name in SEED_CATEGORIES:
        c = models.Category(name=name)
        db.add(c)
        db.commit()
        db.refresh(c)
        cats[name] = c.id

    for name, sku, cat, unit, price, qty, min_q in SEED_PRODUCTS:
        db.add(
            models.Product(
                name=name,
                sku=sku,
                category_id=cats[cat],
                unit=unit,
                price=price,
                quantity=qty,
                min_quantity=min_q,
            )
        )
    db.commit()

    # Стартовые заказы для «жизни» на главной
    if db.query(models.Order).count() == 0:
        demo_orders = [
            ("ООО Ромашка", "new", [("NB-001", 1), ("MS-003", 2)]),
            ("ИП Иванов", "confirmed", [("KB-005", 3), ("PP-015", 5)]),
            ("ООО Вектор", "shipped", [("MN-007", 1), ("CB-011", 4)]),
            ("Петров П.П.", "done", [("PN-016", 10), ("NB-020", 2)]),
            ("Сидорова А.", "cancelled", [("AU-009", 1)]),
        ]
        n = 1
        for customer, status, items in demo_orders:
            order = models.Order(
                number=f"ORD-{n:04d}",
                customer=customer,
                status=status,
                total=0,
            )
            db.add(order)
            db.commit()
            db.refresh(order)
            total = 0
            for sku, qty in items:
                p = db.query(models.Product).filter(models.Product.sku == sku).first()
                if not p:
                    continue
                db.add(
                    models.OrderItem(
                        order_id=order.id,
                        product_id=p.id,
                        quantity=qty,
                        price=p.price,
                    )
                )
                total += p.price * qty
                # для подтверждённых/отправленных/выполненных — списываем со склада
                if status in ("confirmed", "shipped", "done"):
                    p.quantity = max(0, p.quantity - qty)
                    db.add(
                        models.Operation(
                            product_id=p.id,
                            type="out",
                            quantity=qty,
                            comment=f"Списание по заказу {order.number}",
                        )
                    )
            order.total = total
            db.commit()
            n += 1

    return len(SEED_PRODUCTS)