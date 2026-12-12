AUTO_APPROVED = {"customer_message", "flag_seller"}


def gate(state: dict) -> dict:
    report = state.get("report", {})
    actions = report.get("proposed_actions", [])

    # Untrusted data -> a human reviews everything
    if report.get("root_cause") == "data_issue":
        return {"auto_actions": [], "needs_approval": actions}

    auto, needs_human = [], []
    for action in actions:
        (auto if action["action_type"] in AUTO_APPROVED else needs_human).append(action)
    return {"auto_actions": auto, "needs_approval": needs_human}