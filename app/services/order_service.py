import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Order


ORDER_PATTERN = re.compile(r"^[A-Za-z0-9-]{3,32}$")


def lookup_order(db: Session, order_id: str, customer_id: str) -> dict | None:
    if not ORDER_PATTERN.fullmatch(order_id):
        raise ValueError("Invalid order ID format")
    order = db.scalar(
        select(Order).where(
            Order.order_id == order_id.upper(),
            Order.customer_id == customer_id,
        )
    )
    if not order:
        return None
    return {
        "order_id": order.order_id,
        "product_summary": order.product_summary,
        "status": order.status,
        "order_date": order.order_date,
        "estimated_delivery": order.estimated_delivery,
        "tracking_reference": order.tracking_reference,
        "last_updated": order.updated_at.isoformat(),
        "demo_data": True,
    }
