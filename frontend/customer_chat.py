import sys
from pathlib import Path

for import_path in (
    Path(__file__).resolve().parents[1],
    Path(__file__).resolve().parent,
):
    import_path_string = str(import_path)
    if import_path_string not in sys.path:
        sys.path.insert(0, import_path_string)

import streamlit as st

from frontend.runtime_config import RuntimeConfigurationError, initialize_runtime


try:
    initialize_runtime()
except RuntimeConfigurationError as exc:
    st.error(str(exc))
    st.stop()

from frontend.direct_services import (
    DirectServiceError,
    ServiceUnavailable,
    get_direct_services,
)
from order_tracking import (
    build_chat_payload,
    order_tracking_state_for_response,
)
from supportai_ui import apply_theme, render_brand, render_hero, render_page_header

try:
    direct_services = get_direct_services()
except DirectServiceError as exc:
    st.error(str(exc))
    st.stop()

apply_theme("Customer support")

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Hello! I’m your SupportAI assistant. How can I help today?",
        }
    ]
if "customer_id" not in st.session_state:
    st.session_state.customer_id = ""
if "created_tickets" not in st.session_state:
    st.session_state.created_tickets = []
if "customer_section" not in st.session_state:
    st.session_state.customer_section = "Chat"
if "pending_support_request" not in st.session_state:
    st.session_state.pending_support_request = False
if "awaiting_order_id" not in st.session_state:
    st.session_state.awaiting_order_id = False
if "pending_order_id" not in st.session_state:
    st.session_state.pending_order_id = None
if "awaiting_customer_id" not in st.session_state:
    st.session_state.awaiting_customer_id = False


def start_new_chat() -> None:
    st.session_state.conversation_id = None
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "A new conversation is ready. How can I help?",
        }
    ]
    st.session_state.pending_support_request = False
    st.session_state.awaiting_order_id = False
    st.session_state.pending_order_id = None
    st.session_state.awaiting_customer_id = False


def send_message(prompt: str) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar=":material/person:"):
        st.write(prompt)

    answer = ""
    message_data = {"role": "assistant", "content": ""}
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        with st.spinner("SupportAI is preparing a response"):
            try:
                payload = build_chat_payload(
                    prompt,
                    st.session_state.conversation_id,
                    st.session_state.customer_id or None,
                    st.session_state.awaiting_order_id,
                    st.session_state.awaiting_customer_id,
                    st.session_state.pending_order_id,
                )
                data = direct_services.send_message(
                    message=payload["message"],
                    conversation_id=payload["conversation_id"],
                    customer_id=payload["customer_id"],
                    order_id=payload.get("order_id"),
                    verification_detail=payload.get("verification_detail"),
                )
                answer = data.message
                (
                    st.session_state.awaiting_order_id,
                    st.session_state.pending_order_id,
                    st.session_state.awaiting_customer_id,
                ) = order_tracking_state_for_response(
                    answer,
                    payload.get("order_id"),
                )
                st.session_state.conversation_id = data.conversation_id
                message_data["sources"] = [
                    source.model_dump() for source in data.sources
                ]
                message_data["ticket_id"] = data.ticket_id
                st.write(answer)
                if data.ticket_id:
                    st.success(f"Support ticket created: {data.ticket_id}")
                    st.session_state.created_tickets.append(
                        {"ticket_id": data.ticket_id, "message": prompt}
                    )
                if data.sources:
                    st.caption(
                        "Sources: "
                        + ", ".join(
                            source.document_name for source in data.sources
                        )
                    )
            except ServiceUnavailable:
                answer = (
                    "The support service is unavailable right now. "
                    "Please try again shortly."
                )
                st.error(answer)
            except DirectServiceError as exc:
                answer = str(exc)
                st.error(answer)
            except ValueError as exc:
                answer = f"Sorry, I could not complete that request: {exc}"
                st.error(answer)

    message_data["content"] = answer
    st.session_state.messages.append(message_data)


with st.sidebar:
    render_brand()
    st.caption("CUSTOMER PORTAL")
    if st.button(
        "New chat",
        icon=":material/add_comment:",
        use_container_width=True,
    ):
        start_new_chat()
        st.session_state.customer_section = "Chat"
        st.rerun()
    st.radio(
        "Workspace",
        ["Chat", "My Tickets", "Help Center", "Settings"],
        key="customer_section",
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("DEMO SUPPORT")
    st.markdown(
        '<span class="supportai-muted">Your conversations are connected to the '
        "SupportAI support assistant.</span>",
        unsafe_allow_html=True,
    )

page = st.session_state.customer_section

if page == "Chat":
    render_hero(
        "How can we help?",
        "Ask a question, check demo order information, or request human support.",
    )
    st.write("")

    for message in st.session_state.messages:
        role = message["role"]
        avatar = ":material/auto_awesome:" if role == "assistant" else ":material/person:"
        with st.chat_message(role, avatar=avatar):
            st.write(message["content"])
            sources = message.get("sources", [])
            if sources:
                st.caption(
                    "Sources: "
                    + ", ".join(source["document_name"] for source in sources)
                )

    if st.session_state.pending_support_request:
        st.session_state.pending_support_request = False
        send_message("I want to talk to a human agent")

    if prompt := st.chat_input("Message SupportAI"):
        send_message(prompt)

elif page == "My Tickets":
    render_page_header(
        "My tickets",
        "References created by SupportAI during this browser session.",
    )
    if not st.session_state.created_tickets:
        with st.container(border=True):
            st.markdown("### No tickets in this session")
            st.markdown(
                '<span class="supportai-muted">If your issue needs a support '
                "representative, start a chat and ask for human support.</span>",
                unsafe_allow_html=True,
            )
    else:
        for item in reversed(st.session_state.created_tickets):
            with st.container(border=True):
                st.markdown(f"**{item['ticket_id']}**")
                st.caption(item["message"])
                st.caption("Created from this support conversation")

elif page == "Help Center":
    render_page_header(
        "Help center",
        "Choose a topic to discuss with the support assistant.",
    )
    topics = [
        ("Orders and delivery", "Ask about an order status or demo tracking details."),
        ("Returns and refunds", "Ask about return policies and next steps."),
        ("Account and product help", "Describe the issue you need help resolving."),
    ]
    for title, description in topics:
        with st.container(border=True):
            st.markdown(f"### {title}")
            st.markdown(
                f'<span class="supportai-muted">{description}</span>',
                unsafe_allow_html=True,
            )
    with st.container(border=True):
        st.markdown("### Human support")
        st.markdown(
            '<span class="supportai-muted">Send a request to connect your '
            "conversation with the support team.</span>",
            unsafe_allow_html=True,
        )
        if st.button(
            "Request human support",
            icon=":material/support_agent:",
        ):
            st.session_state.customer_section = "Chat"
            st.session_state.pending_support_request = True
            st.rerun()

elif page == "Settings":
    render_page_header(
        "Settings",
        "Manage the demo customer identifier used for order lookups.",
    )
    with st.container(border=True):
        st.markdown("### Customer profile")
        st.text_input(
            "Demo customer ID",
            key="customer_id",
            help="Use CUST-1001 or CUST-1002 for the matching demo orders.",
        )
        st.caption("The customer ID is only sent with a chat request when provided.")

