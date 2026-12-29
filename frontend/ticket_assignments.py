from collections.abc import Mapping, Sequence


def active_support_agent_usernames(
    users: Sequence[Mapping[str, object]],
) -> list[str]:
    usernames = []
    for user in users:
        username = user.get("username")
        if (
            user.get("role") == "support_agent"
            and user.get("is_active") is True
            and isinstance(username, str)
            and username
        ):
            usernames.append(username)
    return usernames


def ticket_assignee_options(
    active_usernames: Sequence[str],
    current_assignee: str | None,
) -> tuple[list[str | None], int]:
    options = [None, *active_usernames]
    selected_index = (
        options.index(current_assignee)
        if current_assignee in active_usernames
        else 0
    )
    return options, selected_index
