import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, Customer, Order
from app.services.order_service import lookup_order


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    session.add_all([
        Customer(id="CUST-1"),
        Customer(id="CUST-2"),
        Order(
            order_id="ORD-001",
            customer_id="CUST-1",
            product_summary="Demo headset",
            status="Shipped",
            order_date="2026-12-20",
            estimated_delivery="2026-12-30",
            tracking_reference="TRACK-1",
        ),
    ])
    session.commit()
    yield session
    session.close()


def test_authorized_order_lookup(db):
    order = lookup_order(db, "ORD-001", "CUST-1")
    assert order["status"] == "Shipped"
    assert order["demo_data"] is True


def test_other_customer_cannot_lookup_order(db):
    assert lookup_order(db, "ORD-001", "CUST-2") is None


def test_invalid_order_format(db):
    with pytest.raises(ValueError):
        lookup_order(db, "!!", "CUST-1")
