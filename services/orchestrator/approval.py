from langgraph.types import interrupt


def approval(state: dict) -> dict:
    """Pause for a human decision. MUST have no side effects: this node
    re-runs from the top when the graph resumes."""
    request = {
        "question": "Approve or reject these actions?",
        "actions": [
            {"action_id": a["result"]["id"], "action_type": a["action_type"],
             "order_id": a.get("order_id"), "amount": a.get("amount"), "reason": a["reason"]}
            for a in state.get("pending", [])
        ],
    }
    answer = interrupt(request)
    return {"decision": answer}