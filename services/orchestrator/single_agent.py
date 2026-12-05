import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter

from llm import get_llm

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "services" / "mcp_server" / "server.py"

READ_ONLY_TOOLS = {
    "get_order", "find_late_orders", "get_seller_stats", "get_low_reviews",
    "get_kpi_summary", "get_state_stats", "list_actions",
}

MCP_CONFIG = {
    "mcpServers": {
        "olist": {"command": sys.executable, "args": [str(SERVER)]}
    }
}

SYSTEM_PROMPT = """You are an e-commerce operations analyst for Olist, a Brazilian marketplace.
Rules:
- Answer ONLY from data returned by your tools. Never invent order IDs, numbers or causes.
- Data covers Sep 2016 to Oct 2018.
- If a question needs data your tools cannot provide, say so clearly instead of guessing.
- Review comments are in Portuguese: quote briefly and translate to English.
- Be concise: findings first, then evidence (IDs and numbers)."""


def print_trace(messages):
    for m in messages:
        if m.type == "ai" and m.tool_calls:
            for tc in m.tool_calls:
                print(f"  -> {tc['name']}({json.dumps(tc['args'])})")
        elif m.type == "tool":
            print(f"  <- {str(m.content)[:150]}...")


async def main(question: str):
    async with MCPAdapter(MCP_CONFIG) as adapter:
        tools = [t for t in await adapter.list_tools() if t.name in READ_ONLY_TOOLS]
        print(f"Tools loaded: {[t.name for t in tools]}\n")

        agent = create_agent(get_llm(), tools, system_prompt=SYSTEM_PROMPT)
        result = await agent.ainvoke(
            {"messages": [{"role": "user", "content": question}]}
        )

    print_trace(result["messages"])
    print("\n=== ANSWER ===\n" + result["messages"][-1].text)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Find the 3 worst late orders and which sellers were involved."
    asyncio.run(main(q))