import json
import os

from sqlalchemy import create_engine, text

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


def create_run(thread_id: str, event: dict) -> None:
    with engine.begin() as c:
        c.execute(text("INSERT INTO ops_runs (thread_id, event, status) "
                       "VALUES (:t, CAST(:e AS jsonb), 'queued')"),
                  {"t": thread_id, "e": json.dumps(event)})


def update_run(thread_id: str, status: str, route=None, report=None, error=None) -> None:
    with engine.begin() as c:
        c.execute(text("""
            UPDATE ops_runs
            SET status = :s, route = COALESCE(:r, route),
                report = COALESCE(CAST(:rep AS jsonb), report),
                error = :err, updated_at = now()
            WHERE thread_id = :t
        """), {"s": status, "r": route, "err": error, "t": thread_id,
               "rep": json.dumps(report) if report is not None else None})


def claim_for_resume(thread_id: str) -> bool:
    """Atomically move paused -> queued. False if the run isn't paused."""
    with engine.begin() as c:
        row = c.execute(text("""
            UPDATE ops_runs SET status = 'queued', updated_at = now()
            WHERE thread_id = :t AND status = 'paused'
            RETURNING thread_id
        """), {"t": thread_id}).first()
    return row is not None


def get_run(thread_id: str) -> dict | None:
    with engine.connect() as c:
        row = c.execute(text("SELECT * FROM ops_runs WHERE thread_id = :t"),
                        {"t": thread_id}).mappings().first()
    return dict(row) if row else None


def list_pending_approvals() -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(text("""
            SELECT a.id AS action_id, a.thread_id, a.action_type, a.order_id, a.amount,
                   a.details->>'reason' AS reason, a.details->>'message' AS message, a.created_at
            FROM ops_actions a
            JOIN ops_runs r ON r.thread_id = a.thread_id AND r.status = 'paused'
            WHERE a.status = 'pending_approval'
            ORDER BY a.created_at
        """)).mappings().all()
    return [dict(r) for r in rows]

def list_runs(limit: int = 50) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(text("""
            SELECT thread_id, event, status, route, report->>'root_cause' AS root_cause,
                   error, created_at, updated_at
            FROM ops_runs ORDER BY created_at DESC LIMIT :lim
        """), {"lim": limit}).mappings().all()
    return [dict(r) for r in rows]


def list_actions(limit: int = 100) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(text("""
            SELECT id, thread_id, action_type, order_id, seller_id, amount, status,
                   decided_by, created_at, decided_at,
                   details->>'reason' AS reason, details->>'message' AS message
            FROM ops_actions ORDER BY id DESC LIMIT :lim
        """), {"lim": limit}).mappings().all()
    return [dict(r) for r in rows]

def find_orphaned_approvals() -> list[dict]:
    """Pending actions whose run is not paused: nobody can decide them."""
    with engine.connect() as c:
        rows = c.execute(text("""
            SELECT a.id, a.thread_id, a.order_id, a.amount, r.status AS run_status
            FROM ops_actions a
            LEFT JOIN ops_runs r ON r.thread_id = a.thread_id
            WHERE a.status = 'pending_approval'
              AND (r.status IS NULL OR r.status IN ('completed', 'failed'))
        """)).mappings().all()
    return [dict(r) for r in rows]