import json


async def _call(tool, args: dict) -> dict:
    out = await tool.ainvoke(args)
    if isinstance(out, list):  # MCP content blocks -> text
        out = "".join(b.get("text", "") for b in out if isinstance(b, dict))
    return json.loads(out) if isinstance(out, str) else out


def _args(action: dict, status: str, thread_id: str | None) -> dict:
    args = {
        "action_type": action["action_type"], "status": status,
        "order_id": action.get("order_id"), "seller_id": action.get("seller_id"),
        "amount": action.get("amount"), "thread_id": thread_id,
        "details": {"reason": action["reason"], "message": action.get("message")},
    }
    return {k: v for k, v in args.items() if v is not None}


def make_executor(record_action):
    async def executor(state: dict, config) -> dict:
        thread_id = config["configurable"].get("thread_id")
        executed, pending, errors = [], [], []

        for a in state.get("auto_actions", []):
            r = await _call(record_action, _args(a, "executed", thread_id))
            (errors if "error" in r else executed).append({**a, "result": r})

        # 4b: refunds are recorded as pending. 4d replaces this with a real pause.
        for a in state.get("needs_approval", []):
            r = await _call(record_action, _args(a, "pending_approval", thread_id))
            (errors if "error" in r else pending).append({**a, "result": r})

        return {"executed": executed, "pending": pending, "errors": errors}

    return executor

def make_decision_executor(decide_action):
    async def apply_decisions(state: dict) -> dict:
        answer = state.get("decision") or {}
        decision = answer.get("decision")
        if decision not in ("approved", "rejected"):
            decision = "rejected"                       # unclear answer -> fail closed
        decided_by = answer.get("decided_by") or "unknown"

        decided, errors = [], []
        for a in state.get("pending", []):
            r = await _call(decide_action, {"action_id": a["result"]["id"],
                                            "decision": decision, "decided_by": decided_by})
            (errors if "error" in r else decided).append({**a, "result": r})
        return {"decided": decided, "errors": errors}

    return apply_decisions