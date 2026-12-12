AUTO_APPROVED = {"customer_message", "flag_seller"}

ALLOWED_BY_ROUTE = {
    "delivery": {"customer_message", "flag_seller", "refund"},
    "complaint": {"customer_message", "refund"},
    "seller": {"flag_seller"},
    "report": set(),
}


def gate(state: dict) -> dict:
    report = state.get("report", {})
    route = state.get("route")
    allowed = ALLOWED_BY_ROUTE.get(route, set())   # unknown route -> nothing allowed

    in_scope, errors = [], []
    for a in report.get("proposed_actions", []):
        if a["action_type"] in allowed:
            in_scope.append(a)
        else:
            errors.append({**a, "result": {"error": f"{a['action_type']} not allowed for route {route}"}})

    if report.get("root_cause") == "data_issue":
        return {"auto_actions": [], "needs_approval": in_scope, "errors": errors}

    auto = [a for a in in_scope if a["action_type"] in AUTO_APPROVED]
    needs = [a for a in in_scope if a["action_type"] not in AUTO_APPROVED]
    return {"auto_actions": auto, "needs_approval": needs, "errors": errors}