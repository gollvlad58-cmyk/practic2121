from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import crud
from app.database import Base, engine, SessionLocal
from app.routers import pages, api

Base.metadata.create_all(bind=engine)

db = SessionLocal()
try:
    crud.seed_data(db)
finally:
    db.close()

app = FastAPI(title="Склад + Заказы")

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(pages.router)
app.include_router(api.router)