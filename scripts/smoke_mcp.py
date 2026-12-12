import sys, json
from server import engine
from sqlalchemy import text

sys.path.insert(0, "services/mcp_server")
from server import get_order, find_late_orders, get_seller_stats, get_low_reviews, get_kpi_summary, get_state_stats, record_action, list_actions

def show(title, data):
    print(f"\n=== {title} ===")
    print(json.dumps(data, indent=2, ensure_ascii=False)[:1500])

late = find_late_orders(min_days_late=10, limit=3)
show("find_late_orders", late)

order = get_order(late[0]["order_id"])
show("get_order", order)

show("get_seller_stats", get_seller_stats(order["items"][0]["seller_id"]))
show("get_low_reviews", get_low_reviews(limit=3))
show("get_kpi_summary", get_kpi_summary("2018-01-01", "2018-02-01"))
show("get_order (bad id)", get_order("abc"))

states = get_state_stats()
show("get_state_stats (top 5)", states[:5])
print(f"\nstates returned: {len(states)}")   # expect 27

show("get_low_reviews (state=RJ)", get_low_reviews(limit=3, state="rj"))
show("find_late_orders (data issue flag)", find_late_orders(min_days_late=100, limit=3))

oid = "1b3190b2dfa9d789e1f14c05b647a14a"   # paid 162.25
show("refund OK (pending)", record_action("refund", "pending_approval", order_id=oid,
                                          amount=50, details={"reason": "smoke test"}))
show("refund too large", record_action("refund", "pending_approval", order_id=oid, amount=9999))
show("invalid action", record_action("delete_order", "executed"))
show("list_actions", list_actions(order_id=oid))

show("duplicate refund blocked", record_action("refund", "pending_approval",
     order_id="72652c482c51119a0a338edba23e0027", amount=10))

with engine.begin() as c:
    n = c.execute(text("DELETE FROM ops_actions WHERE details->>'reason' = 'smoke test'")).rowcount
print(f"\ncleaned up {n} smoke-test row(s)")