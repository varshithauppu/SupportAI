import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, Conversation
from app.services.ticket_service import create_ticket


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    session.add(Conversation(id="conv-test", status="Active"))
    session.commit()
    yield session
    session.close()


def test_ticket_creation(db):
    ticket = create_ticket(
        db,
        conversation_id="conv-test",
        subject="Delivery issue",
        description="My demo package is late",
        category="Delivery",
        priority="High",
        escalation_reason="Customer requested help",
    )
    assert ticket.id.startswith("TKT-")
    assert ticket.status == "Escalated"


def test_duplicate_ticket_is_reused(db):
    first = create_ticket(
        db,
        conversation_id="conv-test",
        subject="Delivery issue",
        description="Same issue",
    )
    second = create_ticket(
        db,
        conversation_id="conv-test",
        subject="Delivery issue",
        description="Same issue",
    )
    assert first.id == second.id
