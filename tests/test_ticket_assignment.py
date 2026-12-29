from frontend.ticket_assignments import (
    active_support_agent_usernames,
    ticket_assignee_options,
)


def test_active_support_agent_usernames_filters_role_and_active_status():
    users = [
        {"username": "support_agent1", "role": "support_agent", "is_active": True},
        {"username": "inactive_agent", "role": "support_agent", "is_active": False},
        {"username": "admin1", "role": "administrator", "is_active": True},
        {"username": "non_boolean_active", "role": "support_agent", "is_active": 1},
    ]

    assert active_support_agent_usernames(users) == ["support_agent1"]


def test_ticket_assignee_options_select_existing_active_assignment():
    options, selected_index = ticket_assignee_options(
        ["support_agent1", "support_agent2"],
        "support_agent2",
    )

    assert options == [None, "support_agent1", "support_agent2"]
    assert options[selected_index] == "support_agent2"


def test_ticket_assignee_options_keep_legacy_assignment_unchanged():
    options, selected_index = ticket_assignee_options(
        ["support_agent1"],
        "former_agent",
    )

    assert options[selected_index] is None
