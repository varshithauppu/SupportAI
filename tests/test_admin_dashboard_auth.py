from frontend.admin_auth import SESSION_EXPIRED_MESSAGE, clear_session_if_unauthorized


def test_unauthorized_response_clears_dashboard_auth_state():
    state = {
        "admin_token": "temporary-test-token",
        "admin_role": "administrator",
        "admin_username": "test-admin",
    }

    handled = clear_session_if_unauthorized(401, state)

    assert handled is True
    assert state["admin_token"] is None
    assert state["admin_role"] is None
    assert state["admin_username"] is None
    assert state["admin_auth_notice"] == SESSION_EXPIRED_MESSAGE


def test_forbidden_response_preserves_dashboard_auth_state():
    state = {
        "admin_token": "temporary-test-token",
        "admin_role": "support_agent",
        "admin_username": "test-agent",
    }

    handled = clear_session_if_unauthorized(403, state)

    assert handled is False
    assert state == {
        "admin_token": "temporary-test-token",
        "admin_role": "support_agent",
        "admin_username": "test-agent",
    }
