import re

from sqlalchemy.orm import Session

from app.config import settings
from app.schemas.schemas import ChatResponse
from app.services.ai_service import AiService
from app.services.escalation_service import escalate, should_escalate
from app.services.memory_service import add_message, get_or_create_conversation, recent_messages
from app.services.order_service import lookup_order
from app.services.rag_service import RagService
from app.services.sentiment_service import analyze_sentiment


ORDER_LOOKUP_PATTERNS = (
    re.compile(r"\btrack(?:ing)?\s+(?:my|the|this)\s+(?:order|package|shipment)\b"),
    re.compile(r"\bwhere\s+(?:is|are)\s+(?:my|the|this)\s+(?:order|package|shipment)\b"),
    re.compile(r"\b(?:my|the|this)\s+(?:order|package|shipment)\s+(?:status|tracking|delivery)\b"),
    re.compile(r"\b(?:status|tracking|delivery)\s+(?:of|for)\s+(?:my|the|this)\s+(?:order|package|shipment)\b"),
    re.compile(r"\b(?:what\s+is|what's|check|show|find)\s+(?:the\s+)?order\s+status\b"),
)


def _is_order_lookup_request(message: str, order_id: str | None) -> bool:
    if order_id:
        return True
    normalized = " ".join(message.lower().split())
    return any(pattern.search(normalized) for pattern in ORDER_LOOKUP_PATTERNS)


class ChatService:
    def __init__(
        self,
        ai_service: AiService | None = None,
        rag_service: RagService | None = None,
    ) -> None:
        self.ai = ai_service or AiService()
        self.rag = rag_service or RagService()

    def respond(
        self,
        db: Session,
        message: str,
        conversation_id: str | None = None,
        customer_id: str | None = None,
        order_id: str | None = None,
        verification_detail: str | None = None,
    ) -> ChatResponse:
        if not message.strip():
            raise ValueError("Message cannot be empty")
        if len(message) > settings.max_message_length:
            raise ValueError("Message is too long")

        try:
            conversation = get_or_create_conversation(db, conversation_id, customer_id)
        except PermissionError as exc:
            raise ValueError(str(exc)) from exc

        sentiment = analyze_sentiment(message)
        add_message(db, conversation.id, "User", message, sentiment)

        sources = []
        tool_result = None
        order_details = None
        escalation_reason = should_escalate(message, sentiment)

        if _is_order_lookup_request(message, order_id):
            if not order_id:
                return self._reply(
                    db, conversation.id, "Please provide your order ID.",
                    sentiment,
                )
            if not customer_id:
                return self._reply(
                    db, conversation.id,
                    "Please provide the customer ID associated with this demo order before I can look it up.",
                    sentiment,
                )
            if verification_detail and verification_detail != customer_id:
                return self._reply(
                    db, conversation.id,
                    "The verification detail does not match the customer ID. I cannot display another customer's order.",
                    sentiment,
                )
            try:
                order = lookup_order(db, order_id, customer_id)
            except ValueError as exc:
                return self._reply(db, conversation.id, str(exc), sentiment)
            if not order:
                return self._reply(
                    db, conversation.id,
                    "I could not find an authorized demo order with those details.",
                    sentiment,
                )
            tool_result = (
                f"Demo order data only: Order {order['order_id']} is {order['status']}; "
                f"product: {order['product_summary']}; "
                f"estimated delivery: {order['estimated_delivery'] or 'not provided'}; "
                f"tracking reference: {order['tracking_reference'] or 'not provided'}."
            )
            order_details = order

        if not tool_result:
            sources = self.rag.retrieve(message)
            context = "\n\n".join(
                f"[{source['document_name']}] {source['excerpt']}" for source in sources
            )
        else:
            context = tool_result

        ticket_id = None
        escalated = False
        if order_details:
            answer = (
                f"Order ID: {order_details['order_id']}\n"
                f"Customer ID: {customer_id}\n"
                f"Status: {order_details['status']}\n"
                "Tracking information: Demo data only."
            )
            if order_details["tracking_reference"]:
                answer += (
                    "\nDemo tracking reference: "
                    f"{order_details['tracking_reference']}"
                )
            if order_details["estimated_delivery"]:
                answer += (
                    "\nEstimated delivery: "
                    f"{order_details['estimated_delivery']}"
                )
        elif escalation_reason:
            ticket_id = escalate(db, conversation, escalation_reason, customer_id, message)
            escalated = True
            answer = (
                f"I have marked this case for human support. Reason: {escalation_reason}. "
                f"A support ticket was created with reference {ticket_id}. "
                "No human agent has been confirmed as available or assigned."
            )
        else:
            history = [
                {"role": item.role, "content": item.content}
                for item in recent_messages(
                    db, conversation.id, settings.conversation_history_limit
                )
            ]
            prompt = self.ai.build_prompt(message, history, context, tool_result)
            try:
                answer = self.ai.generate(prompt)
            except RuntimeError as exc:
                answer = str(exc)

        assistant_message = add_message(db, conversation.id, "Assistant", answer, "Unknown")
        return ChatResponse(
            conversation_id=conversation.id,
            message=answer,
            sentiment=sentiment,
            sources=sources,
            ticket_id=ticket_id,
            escalated=escalated,
        )

    def _reply(
        self,
        db: Session,
        conversation_id: str,
        answer: str,
        sentiment: str,
    ) -> ChatResponse:
        add_message(db, conversation_id, "Assistant", answer, "Unknown")
        return ChatResponse(
            conversation_id=conversation_id,
            message=answer,
            sentiment=sentiment,
            sources=[],
        )
