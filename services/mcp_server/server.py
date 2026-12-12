import os
import json
from datetime import date, datetime
from decimal import Decimal

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
mcp = MCPServer("olist-ops")

MAX_ROWS = 50


# ---------- helpers ----------
def _clean(v):
    """Convert DB types into JSON-friendly values."""
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def _rows(sql: str, **params) -> list[dict]:
    with engine.connect() as c:
        result = c.execute(text(sql), params)
        return [{k: _clean(v) for k, v in r._mapping.items()} for r in result]


def _cap(limit: int) -> int:
    return max(1, min(limit, MAX_ROWS))

def _write(sql: str, **params) -> list[dict]:
    """Run an INSERT/UPDATE inside a transaction (auto-commit on success)."""
    with engine.begin() as c:
        result = c.execute(text(sql), params)
        return [{k: _clean(v) for k, v in r._mapping.items()} for r in result]

LATE_FLAG = """
    CASE WHEN o.order_delivered_customer_date IS NULL THEN NULL
         WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1.0
         ELSE 0.0 END
"""


# ---------- tools ----------
@mcp.tool()
def get_order(order_id: str) -> dict:
    """Get full details of one order: status, all timeline dates (purchase, approval,
    handoff to carrier, estimated and actual delivery), customer location, items
    (category, seller, price, freight, seller's shipping deadline and whether the
    seller shipped late), payments and review. Use this to investigate a specific
    order, including whether a delay was caused by the seller or the carrier."""
    order = _rows("""
        SELECT o.order_id, o.order_status, o.order_purchase_timestamp, o.order_approved_at,
               o.order_delivered_carrier_date, o.order_estimated_delivery_date,
               o.order_delivered_customer_date, c.customer_city, c.customer_state,
               EXTRACT(DAY FROM o.order_delivered_customer_date
                       - o.order_estimated_delivery_date)::int AS days_late,
               o.order_delivered_customer_date - o.order_estimated_delivery_date
                       > INTERVAL '60 days' AS possible_data_issue
        FROM orders o JOIN customers c ON c.customer_id = o.customer_id
        WHERE o.order_id = :oid
    """, oid=order_id)
    if not order:
        return {"error": f"Order {order_id} not found"}

    items = _rows("""
        SELECT oi.order_item_id, oi.seller_id, oi.price, oi.freight_value,
               oi.shipping_limit_date,
               o.order_delivered_carrier_date > oi.shipping_limit_date AS seller_shipped_late,
               COALESCE(t.product_category_name_english, p.product_category_name) AS category
        FROM order_items oi
        JOIN orders o ON o.order_id = oi.order_id
        LEFT JOIN products p ON p.product_id = oi.product_id
        LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name
        WHERE oi.order_id = :oid
    """, oid=order_id)
    payments = _rows("""
        SELECT payment_type, payment_installments, payment_value
        FROM payments WHERE order_id = :oid
    """, oid=order_id)
    reviews = _rows("""
        SELECT review_score, review_comment_title, review_comment_message, review_creation_date
        FROM reviews WHERE order_id = :oid
    """, oid=order_id)

    return {**order[0], "items": items, "payments": payments, "reviews": reviews}


@mcp.tool()
def find_late_orders(min_days_late: int = 1, limit: int = 20) -> list[dict]:
    """List delivered orders that arrived at least `min_days_late` days after
    the estimated delivery date, worst first. Max 50 rows."""
    return _rows("""
        SELECT order_id, order_estimated_delivery_date, order_delivered_customer_date,
                EXTRACT(DAY FROM order_delivered_customer_date - order_estimated_delivery_date)::int
                   AS days_late,
               order_delivered_customer_date - order_estimated_delivery_date
                   > INTERVAL '60 days' AS possible_data_issue
        FROM orders
        WHERE order_delivered_customer_date - order_estimated_delivery_date
              >= make_interval(days => :d)
        ORDER BY days_late DESC, order_id
        LIMIT :lim
    """, d=min_days_late, lim=_cap(limit))


@mcp.tool()
def get_seller_stats(seller_id: str) -> dict:
    """Performance summary for one seller: location, order count,
    late-delivery rate, average review score and number of bad reviews (score <= 2).
    Use this to judge whether a seller is causing problems.
    seller_fault_share_of_late = share of this seller's late orders where the seller
    shipped after its deadline (vs carrier delay)."""
    seller = _rows("SELECT seller_id, seller_city, seller_state FROM sellers WHERE seller_id = :sid",
                   sid=seller_id)
    if not seller:
        return {"error": f"Seller {seller_id} not found"}

    delivery = _rows(f"""
        SELECT COUNT(*) AS orders, ROUND(AVG({LATE_FLAG}), 3) AS late_rate
        FROM orders o
        WHERE o.order_id IN (SELECT order_id FROM order_items WHERE seller_id = :sid)
    """, sid=seller_id)
    reviews = _rows("""
        SELECT ROUND(AVG(review_score)::numeric, 2) AS avg_review,
               SUM(CASE WHEN review_score <= 2 THEN 1 ELSE 0 END) AS bad_reviews
        FROM reviews
        WHERE order_id IN (SELECT order_id FROM order_items WHERE seller_id = :sid)
    """, sid=seller_id)

    fault = _rows("""
        SELECT COUNT(DISTINCT o.order_id) AS late_orders,
               ROUND(AVG(CASE WHEN o.order_delivered_carrier_date > oi.shipping_limit_date
                              THEN 1.0 ELSE 0.0 END), 3) AS seller_fault_share_of_late
        FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
        WHERE oi.seller_id = :sid
          AND o.order_delivered_customer_date > o.order_estimated_delivery_date
    """, sid=seller_id)
    
    return {**seller[0], **delivery[0], **reviews[0], **fault[0]}


@mcp.tool()
def get_low_reviews(max_score: int = 2, limit: int = 20, with_comment_only: bool = True,
                    state: str | None = None) -> list[dict]:
    """List recent low-score reviews (score <= max_score), newest first. Comments are
    in Portuguese. Optionally filter by customer state (2-letter code, e.g. 'RJ').
    Note: newest-first means results cover a narrow recent window, not the full period."""
    filters = ["r.review_score <= :s"]
    params = {"s": max_score, "lim": _cap(limit)}
    if with_comment_only:
        filters.append("r.review_comment_message IS NOT NULL")
    if state:
        filters.append("c.customer_state = :st")
        params["st"] = state.upper()

    return _rows(f"""
        SELECT r.review_id, r.order_id, r.review_score, r.review_comment_title,
               r.review_comment_message, r.review_creation_date, c.customer_state
        FROM reviews r
        JOIN orders o ON o.order_id = r.order_id
        JOIN customers c ON c.customer_id = o.customer_id
        WHERE {' AND '.join(filters)}
        ORDER BY r.review_creation_date DESC, r.review_id
        LIMIT :lim
    """, **params)


@mcp.tool()
def get_kpi_summary(start_date: str, end_date: str) -> dict:
    """Business KPIs for orders purchased between start_date (inclusive) and
    end_date (exclusive), format YYYY-MM-DD. Data covers 2016-09 to 2018-10.
    Returns order count, late-delivery rate and average delivery days."""
    return _rows(f"""
        SELECT COUNT(*) AS orders,
               ROUND(AVG({LATE_FLAG}), 3) AS late_rate,
               ROUND(AVG(EXTRACT(EPOCH FROM (o.order_delivered_customer_date
                     - o.order_purchase_timestamp)) / 86400)::numeric, 1) AS avg_delivery_days
        FROM orders o
        WHERE o.order_purchase_timestamp >= CAST(:start AS timestamp)
          AND o.order_purchase_timestamp <  CAST(:end AS timestamp)
    """, start=start_date, end=end_date)[0]

@mcp.tool()
def get_state_stats() -> list[dict]:
    """Delivery and satisfaction KPIs for every Brazilian customer state (27 rows):
    order count, late-delivery rate and average review score. Use this for any
    question about a region or location. States are 2-letter codes, e.g.
    RJ = Rio de Janeiro, SP = São Paulo, MG = Minas Gerais."""
    return _rows(f"""
        WITH r AS (
            SELECT order_id, AVG(review_score) AS score
            FROM reviews GROUP BY order_id
        )
        SELECT c.customer_state AS state,
               COUNT(*) AS orders,
               ROUND(AVG({LATE_FLAG}), 3) AS late_rate,
               ROUND(AVG(r.score)::numeric, 2) AS avg_review
        FROM orders o
        JOIN customers c ON c.customer_id = o.customer_id
        LEFT JOIN r ON r.order_id = o.order_id
        GROUP BY c.customer_state
        ORDER BY orders DESC
    """)

VALID_ACTIONS = {"customer_message", "flag_seller", "refund"}
VALID_STATUSES = {"executed", "pending_approval", "approved", "rejected"}


@mcp.tool()
def record_action(action_type: str, status: str, order_id: str | None = None,
                  seller_id: str | None = None, amount: float | None = None,
                  details: dict | None = None, thread_id: str | None = None,
                  decided_by: str | None = None) -> dict:
    """Record an operational action in the audit log. INTERNAL: called by the
    system executor only, never by analysis agents."""
    if action_type not in VALID_ACTIONS:
        return {"error": f"Invalid action_type: {action_type}"}
    if status not in VALID_STATUSES:
        return {"error": f"Invalid status: {status}"}

    if action_type == "refund":
        if not order_id or amount is None or amount <= 0:
            return {"error": "Refund needs order_id and a positive amount"}
        paid = _rows("SELECT COALESCE(SUM(payment_value), 0) AS paid FROM payments "
                     "WHERE order_id = :oid", oid=order_id)[0]["paid"]
        if amount > paid:
            return {"error": f"Refund {amount} exceeds amount paid {paid}"}

    key_col, key_val = (("seller_id", seller_id) if action_type == "flag_seller"
                        else ("order_id", order_id))
    if key_val:
        dup = _rows(f"""
            SELECT id, status FROM ops_actions
            WHERE action_type = :atype AND {key_col} = :kv
              AND status IN ('executed', 'pending_approval', 'approved')
            LIMIT 1
        """, atype=action_type, kv=key_val)
        if dup:
            return {"error": f"Duplicate {action_type}: already exists "
                             f"(id {dup[0]['id']}, {dup[0]['status']})"}
            
    return _write("""
        INSERT INTO ops_actions (thread_id, action_type, order_id, seller_id, amount,
                                 details, status, decided_by, decided_at)
        VALUES (:tid, :atype, :oid, :sid, :amt, CAST(:details AS jsonb), :status, :by,
                CASE WHEN :status IN ('approved', 'rejected') THEN now() END)
        RETURNING id, action_type, status, created_at
    """, tid=thread_id, atype=action_type, oid=order_id, sid=seller_id, amt=amount,
         details=json.dumps(details or {}), status=status, by=decided_by)[0]


@mcp.tool()
def list_actions(order_id: str | None = None, seller_id: str | None = None,
                 status: str | None = None, limit: int = 20) -> list[dict]:
    """List recorded operational actions (customer messages, seller flags, refunds),
    newest first. Filter by order_id, seller_id and/or status. Use this to check whether
    an order already has a refund or message, or a seller is already flagged, before
    proposing another."""
    filters, params = ["TRUE"], {"lim": _cap(limit)}
    if order_id:
        filters.append("order_id = :oid"); params["oid"] = order_id
    if seller_id:
        filters.append("seller_id = :sid"); params["sid"] = seller_id
    if status:
        filters.append("status = :st"); params["st"] = status
    return _rows(f"""
        SELECT id, action_type, order_id, seller_id, amount, details, status,
               decided_by, created_at, decided_at
        FROM ops_actions WHERE {' AND '.join(filters)}
        ORDER BY created_at DESC, id DESC LIMIT :lim
    """, **params)
    
@mcp.tool()
def decide_action(action_id: int, decision: str, decided_by: str) -> dict:
    """Approve or reject a pending action. INTERNAL: system executor only."""
    if decision not in ("approved", "rejected"):
        return {"error": f"Invalid decision: {decision}"}
    if not decided_by:
        return {"error": "decided_by is required"}

    rows = _write("""
        UPDATE ops_actions
        SET status = :d, decided_by = :by, decided_at = now()
        WHERE id = :id AND status = 'pending_approval'
        RETURNING id, action_type, order_id, amount, status, decided_by, decided_at
    """, d=decision, by=decided_by, id=action_id)
    if not rows:
        return {"error": f"Action {action_id} is not pending (already decided or missing)"}
    return rows[0]

if __name__ == "__main__":
    if os.getenv("MCP_TRANSPORT") == "http":
        mcp.run(transport="streamable-http", host="0.0.0.0",
                port=int(os.getenv("MCP_PORT", "8001")))
    else:
        mcp.run()  # stdio for local dev, Inspector and the CLI