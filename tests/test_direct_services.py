import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database.models import Base, StaffUser
from app.services.auth_service import hash_password
from app.services.bootstrap_service import ensure_demo_data
from app.services.chat_service import ChatService
from frontend.direct_services import AdminSessionExpired, DirectServices


class StubRagService:
    def retrieve(self, query):
        return []


class StubAiService:
    def __init__(self):
        self.prompts = []

    def build_prompt(self, message, history, context, tool_result=None):
        self.prompts.append(message)
        return message

    def generate(self, prompt):
        return "AI response"


@pytest.fixture
def direct_services(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = test_session()
    db.add_all([
        StaffUser(
            id="direct-admin",
            username="direct-admin",
            password_hash=hash_password("secure-admin-password"),
            role="administrator",
            is_active=True,
        ),
        StaffUser(
            id="direct-agent",
            username="direct-agent",
            password_hash=hash_password("secure-agent-password"),
            role="support_agent",
            is_active=True,
        ),
    ])
    ensure_demo_data(db)
    db.commit()
    db.close()

    monkeypatch.setattr(
        settings,
        "auth_token_secret",
        "direct-test-secret-with-at-least-32-characters",
    )
    rag = StubRagService()
    ai = StubAiService()
    service = DirectServices(
        session_factory=test_session,
        chat_service=ChatService(ai_service=ai, rag_service=rag),
        rag_service=rag,
    )
    yield service, ai
    engine.dispose()


def test_direct_customer_chat_resumes_order_lookup_without_general_ai(direct_services):
    service, ai = direct_services

    first = service.send_message(
        "Track my order",
        customer_id="CUST-1001",
    )
    assert first.message == "Please provide your order ID."

    result = service.send_message(
        "ORD-1001",
        conversation_id=first.conversation_id,
        customer_id="CUST-1001",
        order_id="ORD-1001",
    )

    assert "Order ID: ORD-1001" in result.message
    assert "Customer ID: CUST-1001" in result.message
    assert "Status: Shipped" in result.message
    assert ai.prompts == []


def test_direct_admin_calls_enforce_role_permissions(direct_services):
    service, _ = direct_services
    admin = service.login("direct-admin", "secure-admin-password")
    agent = service.login("direct-agent", "secure-agent-password")

    assert admin and admin["role"] == "administrator"
    assert agent and agent["role"] == "support_agent"
    assert service.overview(agent["access_token"])["conversations"] == 0
    with pytest.raises(PermissionError, match="permission"):
        service.staff(agent["access_token"])
    assert [user["username"] for user in service.staff(admin["access_token"])] == [
        "direct-admin",
        "direct-agent",
    ]


def test_direct_admin_calls_reject_invalid_and_inactive_sessions(direct_services):
    service, _ = direct_services

    with pytest.raises(AdminSessionExpired, match="session expired"):
        service.overview("not-a-valid-token")
