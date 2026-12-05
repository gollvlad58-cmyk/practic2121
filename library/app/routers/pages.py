from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import crud, schemas, models
from app.database import get_db

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


# ---------- Dashboard ----------
@router.get("/")
def dashboard(request: Request, db: Session = Depends(get_db)):
    data = crud.dashboard_data(db)
    return templates.TemplateResponse(
        request=request, name="dashboard.html", context=data
    )


# ---------- Товары ----------
@router.get("/products")
def products(
    request: Request,
    q: str | None = None,
    category_id: str | None = None,
    low_only: bool = False,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    cat_id: int | None = None
    if category_id:
        try:
            cat_id = int(category_id)
        except ValueError:
            cat_id = None

    products = crud.get_products(db, q=q, category_id=cat_id, low_only=low_only)
    categories = crud.get_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "products": products,
            "categories": categories,
            "q": q or "",
            "current_category": cat_id or "",
            "low_only": low_only,
            "error": error,
        },
    )


@router.get("/products/new")
def new_product_form(request: Request, db: Session = Depends(get_db)):
    categories = crud.get_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="product_form.html",
        context={"product": None, "action": "/products", "categories": categories},
    )


@router.post("/products")
def create_product(
    name: str = Form(...),
    sku: str = Form(...),
    category_id: int | None = Form(None),
    unit: str = Form("шт"),
    price: int = Form(0),
    quantity: int = Form(0),
    min_quantity: int = Form(0),
    db: Session = Depends(get_db),
):
    crud.create_product(
        db,
        schemas.ProductCreate(
            name=name, sku=sku, category_id=category_id, unit=unit,
            price=price, quantity=quantity, min_quantity=min_quantity,
        ),
    )
    return RedirectResponse(url="/products", status_code=303)


@router.get("/products/{product_id}/edit")
def edit_product_form(product_id: int, request: Request, db: Session = Depends(get_db)):
    product = crud.get_product(db, product_id)
    if not product:
        raise HTTPException(404, "Товар не найден")
    categories = crud.get_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="product_form.html",
        context={
            "product": product,
            "action": f"/products/{product_id}",
            "categories": categories,
        },
    )


@router.post("/products/{product_id}")
def update_product(
    product_id: int,
    name: str = Form(...),
    sku: str = Form(...),
    category_id: int | None = Form(None),
    unit: str = Form("шт"),
    price: int = Form(0),
    min_quantity: int = Form(0),
    db: Session = Depends(get_db),
):
    crud.update_product(
        db,
        product_id,
        schemas.ProductUpdate(
            name=name, sku=sku, category_id=category_id,
            unit=unit, price=price, min_quantity=min_quantity,
        ),
    )
    return RedirectResponse(url="/products", status_code=303)


@router.post("/products/{product_id}/delete")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    crud.delete_product(db, product_id)
    return RedirectResponse(url="/products", status_code=303)


@router.post("/products/{product_id}/operation")
def do_operation(
    product_id: int,
    type: str = Form(...),
    quantity: int = Form(...),
    comment: str | None = Form(None),
    db: Session = Depends(get_db),
):
    try:
        crud.create_operation(
            db, product_id,
            schemas.OperationCreate(type=type, quantity=quantity, comment=comment or None),
        )
    except ValueError as e:
        return RedirectResponse(url=f"/products?error={e}", status_code=303)
    return RedirectResponse(url="/products", status_code=303)


@router.get("/products/{product_id}/history")
def product_history(product_id: int, request: Request, db: Session = Depends(get_db)):
    product = crud.get_product(db, product_id)
    if not product:
        raise HTTPException(404, "Товар не найден")
    operations = crud.get_operations(db, product_id=product_id)
    return templates.TemplateResponse(
        request=request, name="history.html",
        context={"product": product, "operations": operations},
    )


# ---------- Категории ----------
@router.get("/categories")
def categories_list(request: Request, db: Session = Depends(get_db)):
    categories = crud.get_categories(db)
    return templates.TemplateResponse(
        request=request,
        name="categories.html",
        context={"categories": categories, "error": None},
    )


@router.post("/categories")
def create_category(
    request: Request,
    name: str = Form(...),
    db: Session = Depends(get_db),
):
    name = name.strip()
    categories = crud.get_categories(db)

    if not name:
        return templates.TemplateResponse(
            request=request,
            name="categories.html",
            context={"categories": categories, "error": "Название не может быть пустым"},
        )

    existing = db.query(models.Category).filter(models.Category.name == name).first()
    if existing:
        return templates.TemplateResponse(
            request=request,
            name="categories.html",
            context={"categories": categories, "error": f"Категория «{name}» уже существует"},
        )

    crud.create_category(db, schemas.CategoryCreate(name=name))
    return RedirectResponse(url="/categories", status_code=303)


# ---------- Заказы ----------
@router.get("/orders")
def orders_list(
    request: Request,
    status_filter: str = "all",
    q: str | None = None,
    db: Session = Depends(get_db),
):
    orders = crud.get_orders(db, status_filter=status_filter, q=q)
    return templates.TemplateResponse(
        request=request, name="orders.html",
        context={"orders": orders, "status_filter": status_filter, "q": q or ""},
    )


@router.get("/orders/new")
def new_order_form(request: Request, db: Session = Depends(get_db)):
    products = crud.get_products(db)
    return templates.TemplateResponse(
        request=request, name="order_form.html",
        context={"products": products, "error": None},
    )


@router.post("/orders")
async def create_order(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    customer = (form.get("customer") or "").strip()
    note = (form.get("note") or "").strip() or None

    product_ids = form.getlist("product_id")
    quantities = form.getlist("quantity")

    items = []
    for pid, qty in zip(product_ids, quantities):
        if not pid or not qty:
            continue
        try:
            pid_int = int(pid)
            qty_int = int(qty)
        except ValueError:
            continue
        if qty_int <= 0:
            continue
        items.append(schemas.OrderItemIn(product_id=pid_int, quantity=qty_int))

    products = crud.get_products(db)

    if not customer or not items:
        return templates.TemplateResponse(
            request=request, name="order_form.html",
            context={"products": products, "error": "Укажите клиента и хотя бы одну позицию"},
        )

    try:
        order = crud.create_order(
            db, schemas.OrderCreate(customer=customer, note=note, items=items)
        )
    except ValueError as e:
        return templates.TemplateResponse(
            request=request, name="order_form.html",
            context={"products": products, "error": str(e)},
        )

    return RedirectResponse(url=f"/orders/{order.id}", status_code=303)


@router.get("/orders/{order_id}")
def order_detail(order_id: int, request: Request, db: Session = Depends(get_db)):
    order = crud.get_order(db, order_id)
    if not order:
        raise HTTPException(404, "Заказ не найден")
    return templates.TemplateResponse(
        request=request, name="order_detail.html",
        context={"order": order, "error": None},
    )


@router.post("/orders/{order_id}/status")
def change_status(
    order_id: int,
    new_status: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        crud.change_order_status(db, order_id, new_status)
    except ValueError as e:
        return RedirectResponse(url=f"/orders/{order_id}?error={e}", status_code=303)
    return RedirectResponse(url=f"/orders/{order_id}", status_code=303)


# ---------- Отчёты ----------
@router.get("/stats")
def stats_page(request: Request, db: Session = Depends(get_db)):
    stats = crud.get_stats(db)
    return templates.TemplateResponse(
        request=request, name="stats.html", context={"stats": stats}
    )