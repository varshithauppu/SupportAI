from frontend.order_tracking import (
    build_chat_payload,
    is_order_id_request_response,
    order_tracking_state_for_response,
)


def test_order_id_followup_is_sent_after_backend_requests_id():
    initial_payload = build_chat_payload(
        "Track my order",
        "conv-test",
        "CUST-TEST",
        awaiting_order_id=False,
    )
    assert "order_id" not in initial_payload

    assert is_order_id_request_response("Please provide your order ID.")

    followup_payload = build_chat_payload(
        "ORD-1001",
        "conv-test",
        "CUST-TEST",
        awaiting_order_id=True,
    )
    assert followup_payload["order_id"] == "ORD-1001"


def test_direct_track_order_includes_order_id_in_chat_payload():
    payload = build_chat_payload(
        "Track order ORD-1001",
        None,
        "CUST-TEST",
        awaiting_order_id=False,
    )

    assert payload["message"] == "Track order ORD-1001"
    assert payload["order_id"] == "ORD-1001"


def test_bare_order_id_is_not_sent_without_pending_lookup():
    payload = build_chat_payload(
        "ORD-1001",
        None,
        "CUST-TEST",
        awaiting_order_id=False,
    )

    assert "order_id" not in payload


def test_customer_id_followup_resumes_lookup_with_both_ids():
    awaiting_order_id, pending_order_id, awaiting_customer_id = (
        order_tracking_state_for_response(
            "Please provide your order ID.",
            None,
        )
    )
    assert awaiting_order_id is True
    assert pending_order_id is None
    assert awaiting_customer_id is False

    order_payload = build_chat_payload(
        "ORD-1001",
        "conv-test",
        None,
        awaiting_order_id=True,
    )
    awaiting_order_id, pending_order_id, awaiting_customer_id = (
        order_tracking_state_for_response(
            "Please provide the customer ID associated with this demo order "
            "before I can look it up.",
            order_payload.get("order_id"),
        )
    )
    assert awaiting_order_id is False
    assert pending_order_id == "ORD-1001"
    assert awaiting_customer_id is True

    customer_payload = build_chat_payload(
        "CUST-1001",
        "conv-test",
        None,
        awaiting_order_id=False,
        awaiting_customer_id=awaiting_customer_id,
        pending_order_id=pending_order_id,
    )
    assert customer_payload["order_id"] == "ORD-1001"
    assert customer_payload["customer_id"] == "CUST-1001"
