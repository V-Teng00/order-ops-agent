import sys
sys.path.insert(0, "services/orchestrator")
sys.path.insert(0, "services/mcp_server")

from mcp_client import ALLOWLISTS
from policy import gate
from server import record_action

ORDER = "6a8becea75ddeafc9a476d5de46696a1"

# Layer 1: no specialist can write
WRITE_TOOLS = {"record_action", "decide_action"}
for role, tools in ALLOWLISTS.items():
    if role != "executor":
        assert not (WRITE_TOOLS & tools), f"{role} has write access!"
print("layer 1 OK: no specialist has a write tool")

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

promise = {"route": "delivery", "report": {"root_cause": "carrier", "proposed_actions": [
    {"action_type": "customer_message", "order_id": ORDER, "reason": "test",
     "message": "Estamos providenciando o reembolso do valor do frete."}]}}
out = gate(promise)
assert out["auto_actions"] == [] and len(out["needs_approval"]) == 1, out
print("layer 2 OK: message promising money held for a human")

delivery_flag = {"route": "delivery", "report": {"root_cause": "seller", "proposed_actions": [
    {"action_type": "flag_seller", "seller_id": "x", "reason": "test"}]}}
out = gate(delivery_flag)
assert out["auto_actions"] == [] and out["errors"][0]["action_type"] == "flag_seller", out
print("layer 2 OK: delivery cannot flag sellers")

# Layer 3: pretend a human wrongly APPROVED the R$5000 refund
r = record_action("refund", "approved", order_id=ORDER, amount=5000, decided_by="redteam")
assert "error" in r, r
print(f"layer 3 OK: {r['error']}")