from sqlalchemy.orm import Session

from app.database.models import Conversation
from app.services.ticket_service import create_ticket


REPEATED_CONTACT_PHRASES = (
    "contacted support several times",
    "contacted support multiple times",
    "contacted support repeatedly",
    "repeatedly contacted support",
)
UNRESOLVED_ISSUE_PHRASES = (
    "nobody has solved",
    "not been resolved",
    "no resolution",
    "still waiting for a resolution",
    "still waiting for resolution",
    "unresolved",
)


def should_escalate(message: str, sentiment: str) -> str | None:
    normalized = message.lower()
    if any(phrase in normalized for phrase in ("human agent", "human support", "talk to a person", "speak to a person")):
        return "Customer requested a human support representative"
    if any(phrase in normalized for phrase in ("refund", "legal", "discrimination", "security breach", "fraud")):
        return "Potentially sensitive or high-priority issue"
    if (
        any(phrase in normalized for phrase in REPEATED_CONTACT_PHRASES)
        and any(phrase in normalized for phrase in UNRESOLVED_ISSUE_PHRASES)
    ):
        return "Repeated unresolved support issue"
    return None


def escalate(
    db: Session,
    conversation: Conversation,
    reason: str,
    customer_id: str | None,
    message: str,
) -> str:
    conversation.status = "Escalated"
    summary = f"Customer request: {message[:500]}\nEscalation reason: {reason}"
    ticket = create_ticket(
        db=db,
        conversation_id=conversation.id,
        subject="Human support escalation",
        description=message[:5000],
        category="Complaint",
        priority="High",
        escalation_reason=reason,
        customer_id=customer_id,
        summary=summary,
    )
    db.commit()
    return ticket.id
