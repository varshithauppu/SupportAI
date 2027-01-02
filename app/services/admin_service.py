from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import (
    Conversation,
    KnowledgeDocument,
    Message,
    StaffUser,
    Ticket,
    TicketNote,
)
from app.services.auth_service import create_staff_user, require_staff_role
from app.services.rag_service import RagService
from app.services.ticket_service import ALLOWED_STATUSES


SUPPORT_ROLES = frozenset({"administrator", "support_agent"})
ADMIN_ROLE = frozenset({"administrator"})


def list_staff(db: Session, staff: StaffUser) -> list[dict]:
    require_staff_role(staff, ADMIN_ROLE)
    users = db.scalars(select(StaffUser).order_by(StaffUser.username)).all()
    return [
        {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat(),
        }
        for user in users
    ]


def create_staff(
    db: Session,
    staff: StaffUser,
    username: str,
    password: str,
    role: str,
) -> dict:
    require_staff_role(staff, ADMIN_ROLE)
    user = create_staff_user(
        db,
        username=username.strip(),
        password=password,
        role=role,
    )
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "is_active": user.is_active,
    }


def get_overview(db: Session, staff: StaffUser) -> dict:
    require_staff_role(staff, SUPPORT_ROLES)
    conversations = db.scalar(select(func.count()).select_from(Conversation)) or 0
    tickets = db.scalar(select(func.count()).select_from(Ticket)) or 0
    open_tickets = db.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.status.in_(
                ["Open", "In Progress", "Waiting for Customer", "Escalated"]
            )
        )
    ) or 0
    resolved = db.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.status.in_(["Resolved", "Closed"]))
    ) or 0
    escalated = db.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.status == "Escalated")
    ) or 0
    negative = db.scalar(
        select(func.count())
        .select_from(Message)
        .where(Message.sentiment == "Negative")
    ) or 0
    return {
        "conversations": conversations,
        "tickets": tickets,
        "open_tickets": open_tickets,
        "resolved_tickets": resolved,
        "escalated_tickets": escalated,
        "negative_messages": negative,
    }


def list_conversations(db: Session, staff: StaffUser) -> list[dict]:
    require_staff_role(staff, SUPPORT_ROLES)
    conversations = db.scalars(
        select(Conversation).order_by(Conversation.updated_at.desc())
    ).all()
    result = []
    for conversation in conversations:
        messages = db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        ).all()
        result.append({
            "id": conversation.id,
            "customer_id": conversation.customer_id,
            "status": conversation.status,
            "updated_at": conversation.updated_at.isoformat(),
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "sentiment": message.sentiment,
                }
                for message in messages
            ],
        })
    return result


def list_tickets(db: Session, staff: StaffUser) -> list[dict]:
    require_staff_role(staff, SUPPORT_ROLES)
    tickets = db.scalars(select(Ticket).order_by(Ticket.updated_at.desc())).all()
    return [
        {
            "id": ticket.id,
            "conversation_id": ticket.conversation_id,
            "subject": ticket.subject,
            "description": ticket.description,
            "category": ticket.category,
            "priority": ticket.priority,
            "status": ticket.status,
            "escalation_reason": ticket.escalation_reason,
            "summary": ticket.summary,
            "assigned_to": ticket.assigned_to,
            "created_at": ticket.created_at.isoformat(),
            "updated_at": ticket.updated_at.isoformat(),
        }
        for ticket in tickets
    ]


def update_ticket(
    db: Session,
    staff: StaffUser,
    ticket_id: str,
    status: str,
    assigned_to: str | None = None,
    note: str | None = None,
) -> dict:
    require_staff_role(staff, SUPPORT_ROLES)
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise LookupError("Ticket not found")
    if status not in ALLOWED_STATUSES:
        raise ValueError("Invalid ticket status")
    ticket.status = status
    if assigned_to is not None:
        ticket.assigned_to = assigned_to
    ticket.updated_at = datetime.now(timezone.utc)
    if note:
        db.add(TicketNote(ticket_id=ticket.id, author=staff.username, content=note))
    db.commit()
    db.refresh(ticket)
    return {"ticket_id": ticket.id, "status": ticket.status}


def list_documents(db: Session, staff: StaffUser) -> list[dict]:
    require_staff_role(staff, ADMIN_ROLE)
    documents = db.scalars(
        select(KnowledgeDocument).order_by(KnowledgeDocument.uploaded_at.desc())
    ).all()
    return [
        {
            "id": document.id,
            "filename": document.filename,
            "file_type": document.file_type,
            "status": document.status,
            "chunk_count": document.chunk_count,
            "error": document.error,
            "uploaded_at": document.uploaded_at.isoformat(),
        }
        for document in documents
    ]


def upload_document(
    db: Session,
    staff: StaffUser,
    filename: str,
    content: bytes,
    rag_service: RagService,
) -> dict:
    require_staff_role(staff, ADMIN_ROLE)
    suffix = Path(filename.replace("\\", "/")).suffix.lower()
    if suffix not in {".pdf", ".txt", ".md"}:
        raise ValueError("Only PDF, TXT, and Markdown files are supported")
    if not content:
        raise ValueError("Uploaded file is empty")
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise ValueError("Uploaded file exceeds the configured size limit")

    document = rag_service.index_content(
        db,
        filename=Path(filename.replace("\\", "/")).name,
        content=content,
    )
    if document.status == "Error":
        raise DocumentIndexingError(
            document.error or "Document could not be indexed"
        )
    return {
        "id": document.id,
        "filename": document.filename,
        "status": document.status,
        "chunk_count": document.chunk_count,
    }


def remove_document(
    db: Session,
    staff: StaffUser,
    document_id: str,
    rag_service: RagService,
) -> bool:
    require_staff_role(staff, ADMIN_ROLE)
    return rag_service.remove_document(db, document_id)


class DocumentIndexingError(Exception):
    pass
