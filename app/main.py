from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database.db import init_db
from app.database.models import Customer, Order
from app.database.db import SessionLocal
from app.api.routes import router
from app.services.auth_service import bootstrap_admin, validate_production_auth_config


def seed_demo_data() -> None:
    db = SessionLocal()
    try:
        if not db.get(Customer, "CUST-1001"):
            db.add_all([
                Customer(id="CUST-1001", name="Asha Demo", email="asha@example.test"),
                Customer(id="CUST-1002", name="Ravi Demo", email="ravi@example.test"),
            ])
            db.flush()
            db.add_all([
                Order(
                    order_id="ORD-1001",
                    customer_id="CUST-1001",
                    product_summary="Demo wireless headphones",
                    status="Shipped",
                    order_date="2026-12-20",
                    estimated_delivery="2026-12-30",
                    tracking_reference="TRACK-DEMO-1001",
                ),
                Order(
                    order_id="ORD-1002",
                    customer_id="CUST-1002",
                    product_summary="Demo travel charger",
                    status="Processing",
                    order_date="2026-12-24",
                    estimated_delivery=None,
                    tracking_reference=None,
                ),
            ])
            db.commit()
    finally:
        db.close()


app = FastAPI(title=settings.app_name, version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    validate_production_auth_config(settings)
    init_db()
    seed_demo_data()
    db = SessionLocal()
    try:
        bootstrap_admin(db, settings)
    finally:
        db.close()


app.include_router(router)

