from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Ticket


ALLOWED_CATEGORIES = {"Order", "Delivery", "Return", "Refund", "Product", "Account", "Technical Issue", "Complaint", "Other"}
ALLOWED_PRIORITIES = {"Low", "Medium", "High", "Urgent"}
ALLOWED_STATUSES = {"Open", "In Progress", "Waiting for Customer", "Escalated", "Resolved", "Closed"}


def create_ticket(
    db: Session,
    conversation_id: str,
    subject: str,
    description: str,
    category: str = "Other",
    priority: str = "Medium",
    escalation_reason: str | None = None,
    customer_id: str | None = None,
    summary: str | None = None,
) -> Ticket:
    if category not in ALLOWED_CATEGORIES:
        category = "Other"
    if priority not in ALLOWED_PRIORITIES:
        priority = "Medium"

    existing = db.scalar(
        select(Ticket).where(
            Ticket.conversation_id == conversation_id,
            Ticket.description == description,
            Ticket.status.in_(["Open", "In Progress", "Waiting for Customer", "Escalated"]),
        )
    )
    if existing:
        return existing

    import uuid
    ticket = Ticket(
        id=f"TKT-{uuid.uuid4().hex[:8].upper()}",
        customer_id=customer_id,
        conversation_id=conversation_id,
        subject=subject[:200],
        description=description,
        category=category,
        priority=priority,
        status="Escalated" if escalation_reason else "Open",
        escalation_reason=escalation_reason,
        summary=summary,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket
