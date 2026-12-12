import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "orchestrator"))
sys.path.insert(0, str(ROOT / "common"))

from dotenv import load_dotenv

load_dotenv()

from arq.connections import RedisSettings
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

import runs
from graph import build_graph
from mcp_client import mcp_tools
from runner import execute

DB_URI = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")


async def startup(ctx):
    stack = AsyncExitStack()
    pool = await stack.enter_async_context(AsyncConnectionPool(
        DB_URI, max_size=10, open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}))
    saver = AsyncPostgresSaver(pool)
    await saver.setup()
    tools = await stack.enter_async_context(mcp_tools())
    ctx["graph"] = build_graph(tools, checkpointer=saver)
    ctx["stack"] = stack
    print("worker ready")


async def shutdown(ctx):
    await ctx["stack"].aclose()


async def _run(ctx, graph_input, thread_id: str) -> str:
    runs.update_run(thread_id, "running")
    try:
        out = await execute(ctx["graph"], graph_input, thread_id)
    except Exception as e:
        runs.update_run(thread_id, "failed", error=f"{type(e).__name__}: {e}")
        raise
    state = out["state"]
    errors = state.get("errors") or []
    runs.update_run(thread_id, out["status"], route=state.get("route"), report=state.get("report"),
                    error=json.dumps(errors, ensure_ascii=False, default=str)[:2000] if errors else None)
    print(f"{thread_id}: {out['status']}")
    return out["status"]


async def process_event(ctx, event: dict, thread_id: str) -> str:
    return await _run(ctx, {"event": event}, thread_id)


async def resume_run(ctx, thread_id: str, answer: dict) -> str:
    return await _run(ctx, Command(resume=answer), thread_id)


class WorkerSettings:
    functions = [process_event, resume_run]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(os.environ["REDIS_URL"])
    max_jobs = 4
    job_timeout = 300
    max_tries = 1