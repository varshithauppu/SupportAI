import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, Conversation, Ticket
from app.services.escalation_service import escalate, should_escalate


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    conversation = Conversation(id="conv-test", status="Active")
    session.add(conversation)
    session.commit()
    yield session
    session.close()


def test_repeated_unresolved_complaint_creates_high_priority_ticket(db):
    message = (
        "My order has not arrived, and I have contacted support several times. "
        "Nobody has solved my problem. I am still waiting for a resolution."
    )
    reason = should_escalate(message, "Neutral")

    assert reason == "Repeated unresolved support issue"

    conversation = db.get(Conversation, "conv-test")
    ticket_id = escalate(db, conversation, reason, None, message)
    ticket = db.get(Ticket, ticket_id)

    assert ticket is not None
    assert ticket.priority == "High"
    assert ticket.status == "Escalated"


def test_negative_sentiment_alone_does_not_trigger_escalation():
    assert should_escalate("This is terrible service.", "Negative") is None


def test_return_and_refund_policy_question_does_not_trigger_escalation():
    assert should_escalate(
        "What is your return and refund policy?",
        "Neutral",
    ) is None


def test_explicit_human_request_triggers_escalation():
    assert should_escalate(
        "I want to speak to a human agent",
        "Neutral",
    ) == "Customer requested a human support representative"


def test_fraud_report_triggers_high_risk_escalation():
    assert should_escalate(
        "I suspect fraud on my account",
        "Negative",
    ) == "Potentially sensitive or high-priority issue"
