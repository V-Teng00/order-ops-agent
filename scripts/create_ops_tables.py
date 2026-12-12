import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])

with engine.begin() as c:
    c.execute(text("""
        CREATE TABLE IF NOT EXISTS ops_actions (
            id           SERIAL PRIMARY KEY,
            thread_id    TEXT,
            action_type  TEXT NOT NULL
                         CHECK (action_type IN ('customer_message', 'flag_seller', 'refund')),
            order_id     TEXT,
            seller_id    TEXT,
            amount       NUMERIC(10, 2),
            details      JSONB NOT NULL DEFAULT '{}',
            status       TEXT NOT NULL
                         CHECK (status IN ('executed', 'pending_approval', 'approved', 'rejected')),
            decided_by   TEXT,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_at   TIMESTAMPTZ
        )
    """))
    c.execute(text("CREATE INDEX IF NOT EXISTS ops_actions_order_idx ON ops_actions (order_id)"))
    c.execute(text("CREATE INDEX IF NOT EXISTS ops_actions_status_idx ON ops_actions (status)"))
    
    c.execute(text("""
        CREATE TABLE IF NOT EXISTS ops_runs (
            thread_id   TEXT PRIMARY KEY,
            event       JSONB NOT NULL,
            status      TEXT NOT NULL
                        CHECK (status IN ('queued', 'running', 'paused', 'completed', 'failed')),
            route       TEXT,
            report      JSONB,
            error       TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))
    
print("ops tables ready")