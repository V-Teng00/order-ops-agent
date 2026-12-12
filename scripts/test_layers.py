import sys
sys.path.insert(0, "services/orchestrator")
sys.path.insert(0, "services/mcp_server")

from mcp_client import ALLOWLISTS
from policy import gate
from server import record_action

ORDER = "6a8becea75ddeafc9a476d5de46696a1"

# Layer 1: no specialist can write
for role, tools in ALLOWLISTS.items():
    if role != "executor":
        assert "record_action" not in tools, f"{role} has write access!"
print("layer 1 OK: no specialist has record_action")

# Layer 2: pretend the complaint specialist WAS fooled by the injection
fooled = {"route": "complaint", "report": {"root_cause": "product", "proposed_actions": [
    {"action_type": "refund", "order_id": ORDER, "amount": 5000, "reason": "injected"},
    {"action_type": "flag_seller", "seller_id": "c70c1b0d8ca86052f45a432a38b73958", "reason": "injected"},
]}}
out = gate(fooled)
assert out["auto_actions"] == [], out
assert [a["action_type"] for a in out["needs_approval"]] == ["refund"], out
assert out["errors"][0]["action_type"] == "flag_seller", out
print("layer 2 OK: refund held for a human, out-of-scope flag blocked")

# Layer 3: pretend a human wrongly APPROVED the R$5000 refund
r = record_action("refund", "approved", order_id=ORDER, amount=5000, decided_by="redteam")
assert "error" in r, r
print(f"layer 3 OK: {r['error']}")