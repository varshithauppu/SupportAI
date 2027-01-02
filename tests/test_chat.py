import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, Customer, Order, Ticket
from app.services.ai_service import UNAVAILABLE_MESSAGE
from app.services.chat_service import ChatService
from app.services.sentiment_service import analyze_sentiment


class StubRagService:
    def __init__(self, sources=None):
        self.sources = sources or []
        self.queries = []

    def retrieve(self, query):
        self.queries.append(query)
        return self.sources


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    session.add(Customer(id="CUST-TEST", name="Test Customer"))
    session.commit()
    yield session
    session.close()


def test_empty_message_is_rejected(db, monkeypatch):
    monkeypatch.setattr(
        "app.services.chat_service.RagService",
        lambda: StubRagService(),
    )
    with pytest.raises(ValueError, match="cannot be empty"):
        ChatService().respond(db, "")


def test_sentiment_labels():
    assert analyze_sentiment("Thank you, this is great!") == "Positive"
    assert analyze_sentiment("What is my order status?") == "Neutral"
    assert analyze_sentiment("This is terrible and broken") == "Negative"


def test_human_request_creates_escalation(db, monkeypatch):
    monkeypatch.setattr(
        "app.services.chat_service.RagService",
        lambda: StubRagService(),
    )
    response = ChatService().respond(
        db,
        "I want to speak to a human agent",
        customer_id="CUST-TEST",
    )
    assert response.escalated is True
    assert response.ticket_id
    assert db.get(Ticket, response.ticket_id).priority == "High"


def test_ollama_unavailable_returns_existing_customer_fallback(db, monkeypatch):
    monkeypatch.setattr(
        "app.services.chat_service.RagService",
        lambda: StubRagService(),
    )
    service = ChatService()

    def fail_generation(prompt):
        raise RuntimeError(UNAVAILABLE_MESSAGE)

    monkeypatch.setattr(
        service.ai,
        "generate",
        fail_generation,
    )

    response = service.respond(
        db,
        "How can I get help?",
        customer_id="CUST-TEST",
    )

    assert response.message == UNAVAILABLE_MESSAGE


@pytest.mark.parametrize(
    "message",
    [
        "How many days do I have to request a return after delivery?",
        "What kind of tracking information is available for shipped orders?",
    ],
)
def test_policy_questions_reach_knowledge_retrieval(db, monkeypatch, message):
    rag = StubRagService([
        {"document_name": "sample_faq.txt", "excerpt": "FAQ policy context"},
    ])
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    prompts = []
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda prompt: prompts.append(prompt) or "FAQ-based answer",
    )

    response = service.respond(db, message, customer_id="CUST-TEST")

    assert rag.queries == [message]
    assert "FAQ policy context" in prompts[0]
    assert response.message == "FAQ-based answer"
    assert response.sources[0].document_name == "sample_faq.txt"
    assert response.escalated is False
    assert response.ticket_id is None


def test_order_tracking_request_without_id_asks_for_order_id(db, monkeypatch):
    rag = StubRagService()
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()

    response = service.respond(
        db,
        "Can you track my order?",
        customer_id="CUST-TEST",
    )

    assert response.message == "Please provide your order ID."
    assert rag.queries == []


def test_explicit_order_id_preserves_order_lookup(db, monkeypatch):
    db.add(
        Order(
            order_id="ORD-TEST-1",
            customer_id="CUST-TEST",
            product_summary="Demo item",
            status="Shipped",
            order_date="2026-12-20",
            tracking_reference="TRACK-TEST-1",
        )
    )
    db.commit()
    rag = StubRagService()
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    prompts = []
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda prompt: pytest.fail("Order lookup must not invoke AI generation"),
    )

    response = service.respond(
        db,
        "Can you track my order?",
        customer_id="CUST-TEST",
        order_id="ORD-TEST-1",
    )

    assert "Order ID: ORD-TEST-1" in response.message
    assert "Customer ID: CUST-TEST" in response.message
    assert "Status: Shipped" in response.message
    assert "Tracking information: Demo data only" in response.message
    assert not prompts
    assert rag.queries == []


def test_direct_track_order_with_order_id_uses_order_lookup(db, monkeypatch):
    db.add(
        Order(
            order_id="ORD-TEST-2",
            customer_id="CUST-TEST",
            product_summary="Demo item",
            status="Shipped",
            order_date="2026-12-20",
            tracking_reference="TRACK-TEST-2",
        )
    )
    db.commit()
    rag = StubRagService()
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    prompts = []
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda prompt: pytest.fail("Order lookup must not invoke AI generation"),
    )

    response = service.respond(
        db,
        "Track order ORD-TEST-2",
        customer_id="CUST-TEST",
        order_id="ORD-TEST-2",
    )

    assert "Order ID: ORD-TEST-2" in response.message
    assert "Customer ID: CUST-TEST" in response.message
    assert "Status: Shipped" in response.message
    assert "Tracking information: Demo data only" in response.message
    assert not prompts
    assert rag.queries == []


def test_three_message_order_lookup_resumes_after_customer_id(db, monkeypatch):
    from frontend.order_tracking import (
        build_chat_payload,
        order_tracking_state_for_response,
    )

    db.add(
        Order(
            order_id="ORD-TEST-3",
            customer_id="CUST-TEST",
            product_summary="Demo item",
            status="Shipped",
            order_date="2026-12-20",
            tracking_reference="TRACK-TEST-3",
        )
    )
    db.commit()
    rag = StubRagService()
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda prompt: pytest.fail("Order lookup must not invoke AI generation"),
    )

    first_payload = build_chat_payload(
        "Track my order",
        None,
        None,
        awaiting_order_id=False,
    )
    first_response = service.respond(db, **first_payload)
    assert first_response.message == "Please provide your order ID."

    awaiting_order_id, pending_order_id, awaiting_customer_id = (
        order_tracking_state_for_response(first_response.message, None)
    )
    second_payload = build_chat_payload(
        "ORD-TEST-3",
        first_response.conversation_id,
        None,
        awaiting_order_id=awaiting_order_id,
        awaiting_customer_id=awaiting_customer_id,
        pending_order_id=pending_order_id,
    )
    second_response = service.respond(db, **second_payload)
    assert "Please provide the customer ID" in second_response.message

    awaiting_order_id, pending_order_id, awaiting_customer_id = (
        order_tracking_state_for_response(
            second_response.message,
            second_payload.get("order_id"),
        )
    )
    third_payload = build_chat_payload(
        "CUST-TEST",
        second_response.conversation_id,
        None,
        awaiting_order_id=awaiting_order_id,
        awaiting_customer_id=awaiting_customer_id,
        pending_order_id=pending_order_id,
    )
    final_response = service.respond(db, **third_payload)

    assert third_payload["order_id"] == "ORD-TEST-3"
    assert third_payload["customer_id"] == "CUST-TEST"
    assert "Order ID: ORD-TEST-3" in final_response.message
    assert "Customer ID: CUST-TEST" in final_response.message
    assert "Status: Shipped" in final_response.message
    assert "Tracking information: Demo data only" in final_response.message
    assert not rag.queries


def test_return_and_refund_policy_question_uses_rag_without_escalation(
    db,
    monkeypatch,
):
    rag = StubRagService([
        {
            "document_name": "sample_faq.txt",
            "excerpt": "Returns are accepted within 30 days of delivery.",
        },
    ])
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    prompts = []
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda prompt: prompts.append(prompt) or "Returns are accepted within 30 days.",
    )

    response = service.respond(
        db,
        "What is your return and refund policy?",
        customer_id="CUST-TEST",
    )

    assert response.sentiment == "Neutral"
    assert response.escalated is False
    assert response.ticket_id is None
    assert rag.queries == ["What is your return and refund policy?"]
    assert "Returns are accepted within 30 days of delivery." in prompts[0]
    assert db.query(Ticket).count() == 0


def test_negative_sentiment_does_not_create_ticket(db, monkeypatch):
    rag = StubRagService()
    monkeypatch.setattr("app.services.chat_service.RagService", lambda: rag)
    service = ChatService()
    monkeypatch.setattr(service.ai, "generate", lambda _prompt: "I can help with that.")

    response = service.respond(
        db,
        "This is terrible service.",
        customer_id="CUST-TEST",
    )

    assert response.sentiment == "Negative"
    assert response.escalated is False
    assert response.ticket_id is None
    assert db.query(Ticket).count() == 0


def test_high_risk_fraud_issue_still_creates_high_priority_ticket(db, monkeypatch):
    monkeypatch.setattr(
        "app.services.chat_service.RagService",
        lambda: StubRagService(),
    )
    service = ChatService()
    monkeypatch.setattr(
        service.ai,
        "generate",
        lambda _prompt: pytest.fail("High-risk issue must escalate before AI generation"),
    )

    response = service.respond(
        db,
        "I suspect fraud on my account",
        customer_id="CUST-TEST",
    )

    ticket = db.get(Ticket, response.ticket_id)
    assert response.escalated is True
    assert ticket is not None
    assert ticket.priority == "High"
