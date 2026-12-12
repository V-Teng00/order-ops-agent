"""Replay historical Olist activity as webhook events."""
import argparse
import os
import sys
import time

import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])
API = os.getenv("API_URL", "http://localhost:8000")
HEADERS = {"X-API-Token": os.environ["API_TOKEN"]}

LATE_SQL = """
    SELECT o.order_id, o.order_delivered_customer_date AS at
    FROM orders o
    WHERE o.order_delivered_customer_date >= CAST(:start AS timestamp)
      AND o.order_delivered_customer_date <  CAST(:end AS timestamp)
      AND o.order_delivered_customer_date - o.order_estimated_delivery_date
          >= make_interval(days => :min_late)
      AND NOT EXISTS (SELECT 1 FROM ops_runs r WHERE r.event->>'order_id' = o.order_id)
      AND NOT EXISTS (SELECT 1 FROM ops_actions a WHERE a.order_id = o.order_id)
    ORDER BY at, o.order_id
    LIMIT :lim
"""

REVIEW_SQL = """
    SELECT r.order_id, r.review_creation_date AS at
    FROM reviews r
    WHERE r.review_creation_date >= CAST(:start AS timestamp)
      AND r.review_creation_date <  CAST(:end AS timestamp)
      AND r.review_score <= 2
      AND r.review_comment_message IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM ops_runs x WHERE x.event->>'order_id' = r.order_id)
      AND NOT EXISTS (SELECT 1 FROM ops_actions a WHERE a.order_id = r.order_id)
    ORDER BY at, r.order_id
    LIMIT :lim
"""


def find_events(args) -> list[dict]:
    p = {"start": args.start, "end": args.end, "min_late": args.min_late}
    with engine.connect() as c:
        late = c.execute(text(LATE_SQL), {**p, "lim": args.max_late}).mappings().all()
        reviews = c.execute(text(REVIEW_SQL), {**p, "lim": args.max_reviews}).mappings().all()

    events, seen = [], set()
    for row, etype in [(r, "late_delivery") for r in late] + [(r, "low_review") for r in reviews]:
        if row["order_id"] in seen:          # one event per order
            continue
        seen.add(row["order_id"])
        events.append({"at": row["at"], "event": {"type": etype, "order_id": row["order_id"]}})

    if args.report:
        events.append({"at": args.end, "event": {"type": "daily_report", "date": args.end}})

    return sorted(events, key=lambda e: str(e["at"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", default="2018-08-01")
    ap.add_argument("--end", default="2018-08-08")
    ap.add_argument("--max-late", type=int, default=6)
    ap.add_argument("--max-reviews", type=int, default=6)
    ap.add_argument("--min-late", type=int, default=3, help="minimum days late")
    ap.add_argument("--no-report", dest="report", action="store_false")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between events")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="skip confirmation")
    args = ap.parse_args()

    events = find_events(args)
    for e in events:
        ev = e["event"]
        print(f"  {str(e['at'])[:16]}  {ev['type']:<14} {ev.get('order_id') or ev.get('date')}")
    print(f"\n{len(events)} events between {args.start} and {args.end}")

    if args.dry_run or not events:
        return
    if not args.yes and input(f"Send {len(events)} events (each costs LLM calls)? [y/N] ").lower() != "y":
        sys.exit("Cancelled.")

    for e in events:
        r = requests.post(f"{API}/webhook", json=e["event"], headers=HEADERS, timeout=10)
        r.raise_for_status()
        print(f"  sent {e['event']['type']:<14} -> {r.json()['thread_id']}")
        time.sleep(args.delay)

    print(f"\nDone. Watch: GET {API}/approvals  and  SELECT status, count(*) FROM ops_runs GROUP BY 1;")


if __name__ == "__main__":
    main()