import re


ORDER_ID_PATTERN = re.compile(r"\bORD-[A-Za-z0-9-]{1,28}\b", re.IGNORECASE)
TRACKING_REQUEST_PATTERN = re.compile(
    r"\b(?:track(?:ing)?|status|where\s+(?:is|are))\b",
    re.IGNORECASE,
)
ORDER_ID_ONLY_PATTERN = re.compile(
    r"ORD-[A-Za-z0-9-]{1,28}",
    re.IGNORECASE,
)
CUSTOMER_ID_ONLY_PATTERN = re.compile(
    r"CUST-[A-Za-z0-9-]{1,27}",
    re.IGNORECASE,
)
ORDER_ID_REQUEST_RESPONSE = "Please provide your order ID."
CUSTOMER_ID_REQUEST_RESPONSE = (
    "Please provide the customer ID associated with this demo order before I can look it up."
)


def build_chat_payload(
    message: str,
    conversation_id: str | None,
    customer_id: str | None,
    awaiting_order_id: bool,
    awaiting_customer_id: bool = False,
    pending_order_id: str | None = None,
) -> dict[str, str | None]:
    payload: dict[str, str | None] = {
        "message": message,
        "conversation_id": conversation_id,
        "customer_id": customer_id,
    }

    order_match = ORDER_ID_PATTERN.search(message)
    if order_match and (
        TRACKING_REQUEST_PATTERN.search(message)
        or (
            awaiting_order_id
            and ORDER_ID_ONLY_PATTERN.fullmatch(message.strip()) is not None
        )
    ):
        payload["order_id"] = order_match.group(0).upper()

    customer_match = CUSTOMER_ID_ONLY_PATTERN.fullmatch(message.strip())
    if awaiting_customer_id and pending_order_id and customer_match:
        payload["order_id"] = pending_order_id
        payload["customer_id"] = customer_match.group(0).upper()

    return payload


def is_order_id_request_response(message: str) -> bool:
    return message.strip().casefold() == ORDER_ID_REQUEST_RESPONSE.casefold()


def order_tracking_state_for_response(
    message: str,
    submitted_order_id: str | None,
) -> tuple[bool, str | None, bool]:
    if is_order_id_request_response(message):
        return True, None, False
    if (
        message.strip().casefold()
        == CUSTOMER_ID_REQUEST_RESPONSE.casefold()
        and submitted_order_id
    ):
        return False, submitted_order_id, True
    return False, None, False
