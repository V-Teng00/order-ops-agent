import asyncio
import json
import os
import sys
import uuid

from dotenv import load_dotenv

load_dotenv()

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from graph import build_graph
from mcp_client import mcp_tools

DB_URI = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
SCRIPT = "python services/orchestrator/run_graph.py"


async def run(graph_input, thread_id: str):
    async with AsyncPostgresSaver.from_conn_string(DB_URI) as saver:
        await saver.setup()                          # creates checkpoint tables once
        async with mcp_tools() as all_tools:
            graph = build_graph(all_tools, checkpointer=saver)
            config = {"configurable": {"thread_id": thread_id}}
            if isinstance(graph_input, Command):
                snapshot = await graph.aget_state(config)
                if not snapshot.values:
                    print(f"No run found for thread_id {thread_id}")
                    return
                if not snapshot.next:
                    print(f"Thread {thread_id} already finished. Nothing to approve.")
                    return
            result = await graph.ainvoke(graph_input, config=config)

    interrupts = result.pop("__interrupt__", None)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

    if interrupts:
        print(f"\n⏸  PAUSED for approval   thread_id = {thread_id}")
        print(json.dumps(interrupts[0].value, indent=2, ensure_ascii=False, default=str))
        print(f"\nApprove: {SCRIPT} approve {thread_id} <your-name>")
        print(f"Reject:  {SCRIPT} reject {thread_id} <your-name>")


if __name__ == "__main__":
    kind = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else None

    if kind in ("approve", "reject"):
        decided_by = sys.argv[3] if len(sys.argv) > 3 else None
        answer = {"decision": "approved" if kind == "approve" else "rejected",
                  "decided_by": decided_by}
        asyncio.run(run(Command(resume=answer), thread_id=arg))
    else:
        if kind == "chat":
            event = {"type": "chat", "text": " ".join(sys.argv[2:])}
        elif kind == "seller_check":
            event = {"type": kind, "seller_id": arg}
        elif kind == "daily_report":
            event = {"type": kind, "date": arg}
        else:
            event = {"type": kind, "order_id": arg}
        asyncio.run(run({"event": event}, thread_id=str(uuid.uuid4())))