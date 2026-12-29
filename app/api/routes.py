from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import (
    Conversation,
    KnowledgeDocument,
    Message,
    StaffUser,
    Ticket,
    TicketNote,
)
from app.schemas.schemas import (
    AdminLogin,
    AdminLoginResponse,
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    OrderLookupRequest,
    StaffUserCreate,
    TicketCreate,
    TicketUpdate,
)
from app.services.chat_service import ChatService
from app.services.auth_service import (
    create_access_token,
    create_staff_user,
    is_strong_token_secret,
    read_access_token,
    verify_password,
)
from app.services.memory_service import get_or_create_conversation
from app.services.order_service import lookup_order
from app.services.rag_service import RagService
from app.services.ticket_service import (
    ALLOWED_STATUSES,
    create_ticket,
)


router = APIRouter()
chat_service = ChatService()
rag_service = RagService()
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_staff(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Session = Depends(get_db),
) -> StaffUser:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Bearer authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = read_access_token(
        credentials.credentials,
        settings.auth_token_secret or "",
    )
    user = db.get(StaffUser, user_id) if user_id else None
    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed_roles: str):
    def role_dependency(
        staff: Annotated[StaffUser, Depends(get_current_staff)],
    ) -> StaffUser:
        if staff.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return staff

    return role_dependency


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(func.count()).select_from(Conversation))
    return {"status": "ok", "database": "connected", "app": settings.app_name}


@router.post("/conversations")
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db)):
    conversation = get_or_create_conversation(db, None, payload.customer_id)
    return {"conversation_id": conversation.id, "status": conversation.status}


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    try:
        return chat_service.respond(
            db=db,
            message=payload.message,
            conversation_id=payload.conversation_id,
            customer_id=payload.customer_id,
            order_id=payload.order_id,
            verification_detail=payload.verification_detail,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/orders/lookup")
def order_lookup(payload: OrderLookupRequest, db: Session = Depends(get_db)):
    try:
        order = lookup_order(db, payload.order_id, payload.customer_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not order:
        raise HTTPException(status_code=404, detail="Authorized demo order not found")
    return order


@router.post("/tickets")
def create_support_ticket(payload: TicketCreate, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, payload.conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    ticket = create_ticket(
        db=db,
        conversation_id=payload.conversation_id,
        subject=payload.subject,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        escalation_reason=payload.escalation_reason,
        customer_id=conversation.customer_id,
    )
    return {"ticket_id": ticket.id, "status": ticket.status}


@router.post("/admin/login", response_model=AdminLoginResponse)
def admin_login(payload: AdminLogin, db: Session = Depends(get_db)):
    if not is_strong_token_secret(settings.auth_token_secret):
        raise HTTPException(status_code=503, detail="Admin authentication is not configured")
    user = db.scalar(select(StaffUser).where(StaffUser.username == payload.username))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {
        "access_token": create_access_token(user.id, settings.auth_token_secret),
        "token_type": "bearer",
        "username": user.username,
        "role": user.role,
    }


@router.get("/admin/users")
def admin_users(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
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


@router.post("/admin/users", status_code=201)
def create_admin_user(
    payload: StaffUserCreate,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    try:
        user = create_staff_user(
            db,
            username=payload.username.strip(),
            password=payload.password,
            role=payload.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "is_active": user.is_active,
    }


@router.get("/admin/overview")
def admin_overview(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    conversations = db.scalar(select(func.count()).select_from(Conversation)) or 0
    tickets = db.scalar(select(func.count()).select_from(Ticket)) or 0
    open_tickets = db.scalar(
        select(func.count()).select_from(Ticket).where(Ticket.status.in_(["Open", "In Progress", "Waiting for Customer", "Escalated"]))
    ) or 0
    resolved = db.scalar(
        select(func.count()).select_from(Ticket).where(Ticket.status.in_(["Resolved", "Closed"]))
    ) or 0
    escalated = db.scalar(
        select(func.count()).select_from(Ticket).where(Ticket.status == "Escalated")
    ) or 0
    negative = db.scalar(
        select(func.count()).select_from(Message).where(Message.sentiment == "Negative")
    ) or 0
    return {
        "conversations": conversations,
        "tickets": tickets,
        "open_tickets": open_tickets,
        "resolved_tickets": resolved,
        "escalated_tickets": escalated,
        "negative_messages": negative,
    }


@router.get("/admin/conversations")
def admin_conversations(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    conversations = db.scalars(select(Conversation).order_by(Conversation.updated_at.desc())).all()
    result = []
    for conversation in conversations:
        messages = db.scalars(
            select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
        ).all()
        result.append({
            "id": conversation.id,
            "customer_id": conversation.customer_id,
            "status": conversation.status,
            "updated_at": conversation.updated_at.isoformat(),
            "messages": [
                {"role": message.role, "content": message.content, "sentiment": message.sentiment}
                for message in messages
            ],
        })
    return result


@router.get("/admin/tickets")
def admin_tickets(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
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


@router.patch("/admin/tickets/{ticket_id}")
def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if payload.status not in ALLOWED_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid ticket status")
    ticket.status = payload.status
    if payload.assigned_to is not None:
        ticket.assigned_to = payload.assigned_to
    ticket.updated_at = datetime.now(timezone.utc)
    if payload.note:
        db.add(TicketNote(ticket_id=ticket.id, author=_staff.username, content=payload.note))
    db.commit()
    db.refresh(ticket)
    return {"ticket_id": ticket.id, "status": ticket.status}


@router.get("/admin/documents")
def admin_documents(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    documents = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.uploaded_at.desc())).all()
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


@router.post("/admin/documents/upload")
async def upload_document(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail="Only PDF, TXT, and Markdown files are supported")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Uploaded file exceeds the configured size limit")

    suffix_safe = suffix
    temp_path = Path(settings.project_root) / "data" / f"upload-{datetime.utcnow().timestamp():.0f}{suffix_safe}"
    temp_path.write_bytes(content)
    try:
        document = rag_service.index_file(db, temp_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    if document.status == "Error":
        raise HTTPException(status_code=422, detail=document.error or "Document could not be indexed")
    return {
        "id": document.id,
        "filename": document.filename,
        "status": document.status,
        "chunk_count": document.chunk_count,
    }


@router.delete("/admin/documents/{document_id}")
def remove_document(
    document_id: str,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    if not rag_service.remove_document(db, document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"removed": True}
