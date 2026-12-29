import os

import httpx
import streamlit as st

from admin_auth import clear_session_if_unauthorized
from conversation_sentiment import conversation_message_sentiment_label
from supportai_ui import (
    apply_theme,
    render_badge,
    render_brand,
    render_hero,
    render_page_header,
)
from ticket_assignments import (
    active_support_agent_usernames,
    ticket_assignee_options,
)


API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

apply_theme("Support administration")

if "admin_token" not in st.session_state:
    st.session_state.admin_token = None
if "admin_role" not in st.session_state:
    st.session_state.admin_role = None
if "admin_username" not in st.session_state:
    st.session_state.admin_username = None
if "admin_auth_notice" not in st.session_state:
    st.session_state.admin_auth_notice = None


def auth_headers() -> dict[str, str]:
    if not st.session_state.admin_token:
        return {}
    return {"Authorization": f"Bearer {st.session_state.admin_token}"}


def handle_unauthorized(response: httpx.Response) -> None:
    if clear_session_if_unauthorized(response.status_code, st.session_state):
        st.rerun()


def api_get(path: str):
    response = httpx.get(f"{API_URL}{path}", headers=auth_headers(), timeout=30)
    handle_unauthorized(response)
    response.raise_for_status()
    return response.json()


def badge_kind(value: str) -> str:
    return value.lower().replace(" ", "-")


def render_distribution(label: str, value: int, total: int, shade: str) -> None:
    percent = round(value / total * 100) if total else 0
    shades = {
        "light": "#efb7c8",
        "mid": "#c77b86",
        "deep": "#a94f68",
        "dark": "#71394c",
    }
    color = shades[shade]
    st.markdown(
        f'<div class="supportai-distribution"><div class="supportai-distribution-label">'
        f'<span>{label}</span><strong>{value}</strong></div>'
        f'<div class="supportai-track"><span style="width:{percent}%;background:{color}"></span></div></div>',
        unsafe_allow_html=True,
    )


def render_ticket(ticket: dict) -> None:
    with st.container(border=True):
        top = st.columns([4, 1, 1])
        with top[0]:
            st.write(ticket["subject"])
            st.caption(ticket["id"])
        with top[1]:
            render_badge(ticket["status"], badge_kind(ticket["status"]))
        with top[2]:
            render_badge(ticket["priority"], badge_kind(ticket["priority"]))

        details = st.columns(3)
        details[0].caption(f"Category: {ticket['category']}")
        details[1].caption(
            f"Assigned to: {ticket['assigned_to'] or 'Unassigned'}"
        )
        details[2].caption(f"Created: {ticket['created_at'][:10]}")
        st.write(ticket["description"])
        if ticket["escalation_reason"]:
            st.caption(f"Escalation reason: {ticket['escalation_reason']}")


if not st.session_state.admin_token:
    left, center, right = st.columns([1, 1.2, 1])
    with center:
        render_brand()
        render_hero(
            "Welcome back",
            "Sign in to your SupportAI workspace.",
            "SECURE STAFF ACCESS",
        )
        st.write("")
        if st.session_state.admin_auth_notice:
            st.warning(st.session_state.admin_auth_notice)
            st.session_state.admin_auth_notice = None
        with st.container(border=True):
            with st.form("admin_login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button(
                    "Sign in",
                    icon=":material/lock_open:",
                    use_container_width=True,
                )
        if submitted:
            try:
                response = httpx.post(
                    f"{API_URL}/admin/login",
                    json={"username": username, "password": password},
                    timeout=15,
                )
                response.raise_for_status()
                login_data = response.json()
                st.session_state.admin_token = login_data["access_token"]
                st.session_state.admin_role = login_data["role"]
                st.session_state.admin_username = login_data["username"]
                st.rerun()
            except httpx.HTTPStatusError as exc:
                try:
                    detail = exc.response.json().get("detail", "Sign-in failed.")
                except ValueError:
                    detail = "Sign-in failed."
                st.error(detail)
            except httpx.HTTPError:
                st.error("The authentication service is unavailable.")
    st.stop()

with st.sidebar:
    render_brand()
    st.caption("SUPPORT WORKSPACE")
    st.caption(f"Signed in as {st.session_state.admin_username}")
    st.caption(
        st.session_state.admin_role.replace("_", " ").title()
    )
    st.divider()
    pages = ["Overview", "Conversations", "Tickets", "Analytics", "Settings"]
    if st.session_state.admin_role == "administrator":
        pages.extend(["Knowledge Base", "Staff"])
    page = st.radio(
        "Workspace",
        pages,
        key="admin_page",
        label_visibility="collapsed",
    )
    if st.button(
        "Sign out",
        icon=":material/logout:",
        use_container_width=True,
    ):
        st.session_state.admin_token = None
        st.session_state.admin_role = None
        st.session_state.admin_username = None
        st.session_state.admin_auth_notice = None
        st.rerun()

try:
    if page == "Overview":
        render_hero(
            "Support overview",
            "A live snapshot of conversations and support activity.",
        )
        overview = api_get("/admin/overview")
        st.write("")
        metric_columns = st.columns(5)
        metrics = [
            ("Conversations", overview["conversations"]),
            ("Open tickets", overview["open_tickets"]),
            ("Resolved", overview["resolved_tickets"]),
            ("Escalated", overview["escalated_tickets"]),
            ("Negative messages", overview["negative_messages"]),
        ]
        for column, (label, value) in zip(metric_columns, metrics):
            column.metric(label, value)

        st.subheader("Customer sentiment")
        st.caption("Negative message count reported by the support API.")
        st.metric("Negative messages", overview["negative_messages"])

    elif page == "Conversations":
        render_page_header(
            "Conversations",
            "Review customer conversations and their recorded sentiment.",
        )
        conversations = api_get("/admin/conversations")
        if not conversations:
            st.info("No conversations yet.")
        else:
            selected = st.selectbox(
                "Conversation",
                options=conversations,
                format_func=lambda item: f"{item['id']} — {item['status']}",
            )
            with st.container(border=True):
                st.caption(f"Customer: {selected['customer_id'] or 'Not identified'}")
                st.caption(f"Conversation status: {selected['status']}")
                for message in selected["messages"]:
                    role = message["role"]
                    with st.chat_message(
                        "assistant" if role == "Assistant" else "user",
                        avatar=(
                            ":material/auto_awesome:"
                            if role == "Assistant"
                            else ":material/person:"
                        ),
                    ):
                        st.write(message["content"])
                        sentiment_label = conversation_message_sentiment_label(
                            role,
                            message.get("sentiment"),
                        )
                        if sentiment_label:
                            render_badge(
                                sentiment_label,
                                badge_kind(sentiment_label),
                            )

    elif page == "Tickets":
        render_page_header(
            "Ticket management",
            "Review priorities, ownership, and customer support status.",
        )
        tickets = api_get("/admin/tickets")
        if not tickets:
            st.info("No support tickets yet.")
        else:
            for ticket in tickets:
                render_ticket(ticket)

            selected_id = st.selectbox(
                "Select a ticket to update",
                [ticket["id"] for ticket in tickets],
            )
            selected = next(
                ticket for ticket in tickets if ticket["id"] == selected_id
            )
            with st.container(border=True):
                st.markdown("### Update ticket")
                status_options = [
                    "Open",
                    "In Progress",
                    "Waiting for Customer",
                    "Escalated",
                    "Resolved",
                    "Closed",
                ]
                status_value = st.selectbox(
                    "Status",
                    status_options,
                    index=status_options.index(selected["status"]),
                )
                current_assignee = selected["assigned_to"]
                if st.session_state.admin_role == "administrator":
                    users = api_get("/admin/users")
                    active_usernames = active_support_agent_usernames(users)
                    if active_usernames:
                        options, selected_index = ticket_assignee_options(
                            active_usernames,
                            current_assignee,
                        )
                        assigned_to = st.selectbox(
                            "Assigned support agent",
                            options,
                            index=selected_index,
                            format_func=lambda username: (
                                f"Keep current assignment ({current_assignee})"
                                if username is None and current_assignee
                                else "Leave unassigned"
                                if username is None
                                else username
                            ),
                        )
                        if (
                            current_assignee
                            and current_assignee not in active_usernames
                        ):
                            st.caption(
                                "The current assignment will be kept unless you "
                                "select an active support agent."
                            )
                    else:
                        st.info(
                            "No active support agents are available. "
                            "The current assignment will be kept."
                        )
                        assigned_to = None
                else:
                    assigned_to = st.text_input(
                        "Assigned to",
                        value=current_assignee or "",
                    )
                note = st.text_area("Internal note")
                if st.button(
                    "Save ticket changes",
                    icon=":material/save:",
                ):
                    response = httpx.patch(
                        f"{API_URL}/admin/tickets/{selected_id}",
                        json={
                            "status": status_value,
                            "assigned_to": assigned_to or None,
                            "note": note or None,
                        },
                        headers=auth_headers(),
                        timeout=30,
                    )
                    handle_unauthorized(response)
                    response.raise_for_status()
                    st.success("Ticket updated.")
                    st.rerun()

    elif page == "Knowledge Base":
        render_page_header(
            "Knowledge base",
            "Manage the documents that support approved AI responses.",
        )
        with st.container(border=True):
            st.markdown("### Add a knowledge document")
            uploaded = st.file_uploader(
                "Choose a PDF, TXT, or Markdown document",
                type=["pdf", "txt", "md"],
            )
            if uploaded and st.button(
                "Index document",
                icon=":material/upload_file:",
            ):
                response = httpx.post(
                    f"{API_URL}/admin/documents/upload",
                    files={
                        "file": (
                            uploaded.name,
                            uploaded.getvalue(),
                            uploaded.type,
                        )
                    },
                    headers=auth_headers(),
                    timeout=120,
                )
                handle_unauthorized(response)
                if response.status_code >= 400:
                    st.error(
                        response.json().get(
                            "detail",
                            "Document upload failed",
                        )
                    )
                else:
                    st.success(f"Indexed {uploaded.name}")
                    st.rerun()

        documents = api_get("/admin/documents")
        st.subheader("Indexed documents")
        if not documents:
            st.info("No knowledge documents uploaded.")
        else:
            for document in documents:
                with st.container(border=True):
                    left, right = st.columns([5, 1])
                    with left:
                        st.write(document["filename"])
                        st.caption(
                            f"{document['status']} · "
                            f"{document['chunk_count']} chunks"
                        )
                        if document["error"]:
                            st.error(document["error"])
                    with right:
                        if st.button(
                            "Remove",
                            key=f"remove-{document['id']}",
                            icon=":material/delete_outline:",
                        ):
                            response = httpx.delete(
                                f"{API_URL}/admin/documents/{document['id']}",
                                headers=auth_headers(),
                                timeout=30,
                            )
                            handle_unauthorized(response)
                            response.raise_for_status()
                            st.rerun()

    elif page == "Staff":
        render_page_header(
            "Staff management",
            "Manage administrator and support-agent accounts.",
        )
        with st.container(border=True):
            st.markdown("### Create a staff account")
            with st.form("create_staff_user"):
                username = st.text_input("Username")
                password = st.text_input("Temporary password", type="password")
                role = st.selectbox(
                    "Role",
                    ["support_agent", "administrator"],
                )
                submitted = st.form_submit_button(
                    "Create account",
                    icon=":material/person_add:",
                )
            if submitted:
                response = httpx.post(
                    f"{API_URL}/admin/users",
                    json={
                        "username": username,
                        "password": password,
                        "role": role,
                    },
                    headers=auth_headers(),
                    timeout=30,
                )
                handle_unauthorized(response)
                if response.status_code >= 400:
                    st.error(
                        response.json().get(
                            "detail",
                            "Could not create staff account",
                        )
                    )
                else:
                    st.success(f"Created {role.replace('_', ' ')} account.")
                    st.rerun()

        users = api_get("/admin/users")
        st.subheader("Team members")
        if not users:
            st.info("No staff accounts found.")
        else:
            for user in users:
                with st.container(border=True):
                    columns = st.columns([3, 2, 1])
                    columns[0].write(user["username"])
                    columns[1].caption(user["role"].replace("_", " ").title())
                    with columns[2]:
                        render_badge(
                            "Active" if user["is_active"] else "Inactive",
                            "resolved" if user["is_active"] else "closed",
                        )

    elif page == "Analytics":
        render_page_header(
            "Analytics",
            "Live summaries calculated from available support records.",
        )
        tickets = api_get("/admin/tickets")
        conversations = api_get("/admin/conversations")
        message_sentiments = [
            message.get("sentiment", "Unknown")
            for conversation in conversations
            for message in conversation["messages"]
            if message["role"] == "User"
        ]
        sentiment_counts = {
            label: message_sentiments.count(label)
            for label in ("Positive", "Neutral", "Negative", "Unknown")
        }
        ticket_statuses = (
            "Open",
            "In Progress",
            "Waiting for Customer",
            "Escalated",
            "Resolved",
            "Closed",
        )
        ticket_priorities = ("Urgent", "High", "Medium", "Low")

        sentiment_columns = st.columns(4)
        for column, label in zip(sentiment_columns, sentiment_counts):
            column.metric(label, sentiment_counts[label])

        left, right = st.columns(2)
        with left:
            with st.container(border=True):
                st.markdown("### Ticket status")
                for index, status in enumerate(ticket_statuses):
                    count = sum(ticket["status"] == status for ticket in tickets)
                    render_distribution(
                        status,
                        count,
                        len(tickets),
                        ("light", "mid", "deep", "dark")[index % 4],
                    )
        with right:
            with st.container(border=True):
                st.markdown("### Ticket priority")
                for index, priority in enumerate(ticket_priorities):
                    count = sum(
                        ticket["priority"] == priority for ticket in tickets
                    )
                    render_distribution(
                        priority,
                        count,
                        len(tickets),
                        ("dark", "deep", "mid", "light")[index],
                    )

        assignments: dict[str, list[dict]] = {}
        for ticket in tickets:
            assignee = ticket["assigned_to"] or "Unassigned"
            assignments.setdefault(assignee, []).append(ticket)
        with st.container(border=True):
            st.markdown("### Ticket ownership")
            if not assignments:
                st.caption("No ticket assignment data is available yet.")
            for assignee, assigned_tickets in assignments.items():
                resolved_count = sum(
                    ticket["status"] in {"Resolved", "Closed"}
                    for ticket in assigned_tickets
                )
                st.write(assignee)
                st.caption(
                    f"{len(assigned_tickets)} tickets · "
                    f"{resolved_count} resolved or closed"
                )

    else:
        render_page_header(
            "Settings",
            "Review the current SupportAI workspace session.",
        )
        with st.container(border=True):
            st.markdown("### Staff account")
            st.write(f"Username: {st.session_state.admin_username}")
            st.write(
                f"Role: {st.session_state.admin_role.replace('_', ' ').title()}"
            )
            st.caption(
                "Sign out from the sidebar to end this authenticated session."
            )

except httpx.HTTPError as exc:
    st.error(f"Could not load dashboard data: {exc}")
