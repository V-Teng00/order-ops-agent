import asyncio
import json
import os
import sys

sys.path.insert(0, "services/orchestrator")
from dotenv import load_dotenv

load_dotenv()

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from graph import build_graph
from mcp_client import mcp_tools

DB_URI = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")


async def main(thread_id: str):
    async with AsyncPostgresSaver.from_conn_string(DB_URI) as saver:
        async with mcp_tools() as tools:
            graph = build_graph(tools, checkpointer=saver)
            snap = await graph.aget_state({"configurable": {"thread_id": thread_id}})
    v = snap.values
    print("next step:", snap.next)
    print(json.dumps({k: v.get(k) for k in ("pending", "decision", "decided", "errors")},
                     indent=2, ensure_ascii=False, default=str))


asyncio.run(main(sys.argv[1]))