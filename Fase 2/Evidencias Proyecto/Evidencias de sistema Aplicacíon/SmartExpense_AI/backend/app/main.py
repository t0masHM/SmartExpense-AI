import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.config import settings
from app.database import Base, SessionLocal, engine, wait_for_database
from app.seed import seed_demo_user
from app.services.digit_model import load_or_train
from app.routers import auth, receipts, reports

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.model_path).parent.mkdir(parents=True, exist_ok=True)
    wait_for_database()
    Base.metadata.create_all(bind=engine)
    if "category" not in {column["name"] for column in inspect(engine).get_columns("receipts")}:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE receipts ADD COLUMN category VARCHAR(80) NOT NULL DEFAULT 'Sin categoría'")
            )
    db = SessionLocal()
    try:
        seed_demo_user(db)
    finally:
        db.close()
    load_or_train(settings.model_path)
    yield


app = FastAPI(
    title="SmartExpense AI",
    summary="Reconstrucción de boletas dañadas, extracción contable y reportes de auditoría.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(receipts.router, prefix="/api/receipts", tags=["receipts"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "smartexpense"}
