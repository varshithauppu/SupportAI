from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock
from typing import Callable, TypeVar

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import SessionLocal, init_db
from app.database.models import StaffUser
from app.schemas.schemas import ChatResponse
from app.services.admin_service import (
    DocumentIndexingError,
    create_staff,
    get_overview,
    list_conversations,
    list_documents,
    list_staff,
    list_tickets,
    remove_document,
    update_ticket,
    upload_document,
)
from app.services.auth_service import (
    authenticate_staff,
    bootstrap_admin,
    create_access_token,
    is_strong_token_secret,
    staff_from_access_token,
)
from app.services.bootstrap_service import ensure_demo_data
from app.services.chat_service import ChatService
from app.services.rag_service import RagService


logger = logging.getLogger(__name__)
_default_services: DirectServices | None = None
_default_services_lock = Lock()
_Result = TypeVar("_Result")


class DirectServiceError(RuntimeError):
    pass


class AdminSessionExpired(DirectServiceError):
    pass


class ServiceUnavailable(DirectServiceError):
    pass


class DirectServices:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
        chat_service: ChatService | None = None,
        rag_service: RagService | None = None,
        initialize_database: bool = False,
    ) -> None:
        self.session_factory = session_factory
        self.rag_service = rag_service or RagService()
        self.chat_service = chat_service or ChatService(rag_service=self.rag_service)
        self.token_secret = settings.auth_token_secret or ""
        if initialize_database:
            self._initialize_database()

    @contextmanager
    def _session(self) -> Generator[Session, None, None]:
        db = self.session_factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _initialize_database(self) -> None:
        try:
            init_db()
            with self._session() as db:
                if settings.should_seed_demo_data:
                    ensure_demo_data(db)
                if settings.admin_username and settings.admin_password:
                    bootstrap_admin(db, settings)
        except SQLAlchemyError as exc:
            logger.error("Direct startup failed category=database_error")
            raise ServiceUnavailable(
                "The support database is temporarily unavailable."
            ) from exc

    def _database_error(self) -> ServiceUnavailable:
        logger.error("Direct operation failed category=database_error")
        return ServiceUnavailable(
            "The support database is temporarily unavailable."
        )

    def send_message(
        self,
        message: str,
        conversation_id: str | None = None,
        customer_id: str | None = None,
        order_id: str | None = None,
        verification_detail: str | None = None,
    ) -> ChatResponse:
        try:
            with self._session() as db:
                return self.chat_service.respond(
                    db=db,
                    message=message,
                    conversation_id=conversation_id,
                    customer_id=customer_id,
                    order_id=order_id,
                    verification_detail=verification_detail,
                )
        except SQLAlchemyError as exc:
            raise self._database_error() from exc

    def login(self, username: str, password: str) -> dict[str, str] | None:
        if not is_strong_token_secret(self.token_secret):
            raise DirectServiceError("Staff authentication is not configured.")
        try:
            with self._session() as db:
                staff = authenticate_staff(db, username, password)
                if not staff:
                    return None
                return {
                    "access_token": create_access_token(
                        staff.id,
                        self.token_secret,
                    ),
                    "username": staff.username,
                    "role": staff.role,
                }
        except SQLAlchemyError as exc:
            raise self._database_error() from exc

    def _admin_operation(
        self,
        token: str,
        operation: Callable[[Session, StaffUser], _Result],
    ) -> _Result:
        if not is_strong_token_secret(self.token_secret):
            raise DirectServiceError("Staff authentication is not configured.")
        try:
            with self._session() as db:
                staff = staff_from_access_token(db, token, self.token_secret)
                if not staff:
                    raise AdminSessionExpired(
                        "Your staff session expired. Please sign in again."
                    )
                try:
                    return operation(db, staff)
                except PermissionError as exc:
                    raise PermissionError("You do not have permission to do that.") from exc
        except SQLAlchemyError as exc:
            raise self._database_error() from exc

    def overview(self, token: str) -> dict:
        return self._admin_operation(
            token,
            lambda db, staff: get_overview(db, staff),
        )

    def conversations(self, token: str) -> list[dict]:
        return self._admin_operation(
            token,
            lambda db, staff: list_conversations(db, staff),
        )

    def tickets(self, token: str) -> list[dict]:
        return self._admin_operation(
            token,
            lambda db, staff: list_tickets(db, staff),
        )

    def update_ticket(
        self,
        token: str,
        ticket_id: str,
        status: str,
        assigned_to: str | None = None,
        note: str | None = None,
    ) -> dict:
        return self._admin_operation(
            token,
            lambda db, staff: update_ticket(
                db,
                staff,
                ticket_id,
                status,
                assigned_to,
                note,
            ),
        )

    def documents(self, token: str) -> list[dict]:
        return self._admin_operation(
            token,
            lambda db, staff: list_documents(db, staff),
        )

    def upload_document(
        self,
        token: str,
        filename: str,
        content: bytes,
    ) -> dict:
        try:
            return self._admin_operation(
                token,
                lambda db, staff: upload_document(
                    db,
                    staff,
                    filename,
                    content,
                    self.rag_service,
                ),
            )
        except DocumentIndexingError as exc:
            raise DirectServiceError(str(exc)) from exc

    def remove_document(self, token: str, document_id: str) -> bool:
        removed = self._admin_operation(
            token,
            lambda db, staff: remove_document(
                db,
                staff,
                document_id,
                self.rag_service,
            ),
        )
        if not removed:
            raise LookupError("Document not found")
        return True

    def staff(self, token: str) -> list[dict]:
        return self._admin_operation(
            token,
            lambda db, staff: list_staff(db, staff),
        )

    def create_staff(
        self,
        token: str,
        username: str,
        password: str,
        role: str,
    ) -> dict:
        return self._admin_operation(
            token,
            lambda db, staff: create_staff(
                db,
                staff,
                username,
                password,
                role,
            ),
        )


def get_direct_services() -> DirectServices:
    global _default_services
    if _default_services is None:
        with _default_services_lock:
            if _default_services is None:
                _default_services = DirectServices(initialize_database=True)
    return _default_services
