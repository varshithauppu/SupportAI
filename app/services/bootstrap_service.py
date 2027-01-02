from sqlalchemy.orm import Session

from app.database.models import Customer, Order


def ensure_demo_data(db: Session) -> None:
    if db.get(Customer, "CUST-1001"):
        return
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
