import logging
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import (
    Conversation,
    StaffUser,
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
    is_strong_token_secret,
    require_staff_role,
    staff_from_access_token,
    authenticate_staff,
)
from app.services.admin_service import (
    DocumentIndexingError,
    create_staff,
    get_overview,
    list_conversations,
    list_documents,
    list_staff,
    list_tickets,
    remove_document as remove_document_service,
    update_ticket as update_ticket_service,
    upload_document as upload_document_service,
)
from app.services.memory_service import get_or_create_conversation
from app.services.order_service import lookup_order
from app.services.rag_service import RagService
from app.services.ticket_service import create_ticket


router = APIRouter()
logger = logging.getLogger(__name__)
chat_service = ChatService()
rag_service = RagService()
bearer_scheme = HTTPBearer(auto_error=False)


def install_exception_handlers(app: FastAPI) -> None:
    async def handle_database_error(
        _request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        logger.error("Request failed category=database_error")
        return JSONResponse(
            status_code=503,
            content={"detail": "The database is temporarily unavailable."},
        )

    async def handle_unexpected_error(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.error("Request failed category=unexpected_error")
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected service error occurred."},
        )

    app.add_exception_handler(SQLAlchemyError, handle_database_error)
    app.add_exception_handler(Exception, handle_unexpected_error)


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
    user = staff_from_access_token(
        db,
        credentials.credentials,
        settings.auth_token_secret or "",
    )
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
        try:
            require_staff_role(staff, frozenset(allowed_roles))
        except PermissionError as exc:
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions",
            ) from exc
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
    user = authenticate_staff(db, payload.username, payload.password)
    if not user:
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
    return list_staff(db, _staff)


@router.post("/admin/users", status_code=201)
def create_admin_user(
    payload: StaffUserCreate,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    try:
        return create_staff(
            db,
            _staff,
            username=payload.username.strip(),
            password=payload.password,
            role=payload.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/admin/overview")
def admin_overview(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    return get_overview(db, _staff)


@router.get("/admin/conversations")
def admin_conversations(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    return list_conversations(db, _staff)


@router.get("/admin/tickets")
def admin_tickets(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    return list_tickets(db, _staff)


@router.patch("/admin/tickets/{ticket_id}")
def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator", "support_agent"))],
    db: Session = Depends(get_db),
):
    try:
        return update_ticket_service(
            db,
            _staff,
            ticket_id,
            payload.status,
            assigned_to=payload.assigned_to,
            note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/admin/documents")
def admin_documents(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    return list_documents(db, _staff)


@router.post("/admin/documents/upload")
async def upload_document(
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        return upload_document_service(
            db,
            _staff,
            filename=file.filename or "",
            content=content,
            rag_service=rag_service,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DocumentIndexingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/admin/documents/{document_id}")
def remove_document(
    document_id: str,
    _staff: Annotated[StaffUser, Depends(require_roles("administrator"))],
    db: Session = Depends(get_db),
):
    if not remove_document_service(db, _staff, document_id, rag_service):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"removed": True}
