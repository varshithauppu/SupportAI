from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Conversation, Message


def get_or_create_conversation(
    db: Session,
    conversation_id: str | None,
    customer_id: str | None = None,
) -> Conversation:
    if conversation_id:
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            if customer_id and conversation.customer_id not in (None, customer_id):
                raise PermissionError("Conversation belongs to a different customer")
            return conversation

    conversation = Conversation(id=conversation_id or "", customer_id=customer_id)
    if not conversation.id:
        import uuid
        conversation.id = f"conv-{uuid.uuid4().hex[:12]}"
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def add_message(db: Session, conversation_id: str, role: str, content: str, sentiment: str = "Unknown") -> Message:
    import uuid
    message = Message(
        id=f"msg-{uuid.uuid4().hex[:12]}",
        conversation_id=conversation_id,
        role=role,
        content=content,
        sentiment=sentiment,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def recent_messages(db: Session, conversation_id: str, limit: int) -> list[Message]:
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))
