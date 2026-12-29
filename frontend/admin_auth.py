from collections.abc import MutableMapping
from typing import Any


SESSION_EXPIRED_MESSAGE = "Your session expired. Please sign in again."


def clear_session_if_unauthorized(
    status_code: int,
    session_state: MutableMapping[str, Any],
) -> bool:
    if status_code != 401:
        return False

    session_state["admin_token"] = None
    session_state["admin_role"] = None
    session_state["admin_username"] = None
    session_state["admin_auth_notice"] = SESSION_EXPIRED_MESSAGE
    return True
