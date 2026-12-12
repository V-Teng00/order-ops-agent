import asyncio
import json
import sys
import uuid

from dotenv import load_dotenv

load_dotenv()

from graph import build_graph
from mcp_client import mcp_tools


async def main(event: dict):
    async with mcp_tools() as all_tools:
        graph = build_graph(all_tools)
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        result = await graph.ainvoke({"event": event}, config=config)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    kind = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if kind == "chat":
        event = {"type": "chat", "text": " ".join(sys.argv[2:])}
    elif kind == "seller_check":
        event = {"type": kind, "seller_id": arg}
    elif kind == "daily_report":
        event = {"type": kind, "date": arg}
    else:
        event = {"type": kind, "order_id": arg}
    asyncio.run(main(event))