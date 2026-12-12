import sys
from contextlib import asynccontextmanager
from pathlib import Path

from langchain.mcp import MCPAdapter

SERVER = Path(__file__).resolve().parents[1] / "mcp_server" / "server.py"
CONFIG = {"mcpServers": {"olist": {"command": sys.executable, "args": [str(SERVER)]}}}

# Layer 1: each role gets ONLY these tools. Unknown role -> KeyError (fail closed).
ALLOWLISTS = {
    "delivery": {"get_order", "get_seller_stats", "get_kpi_summary", "list_actions"},
    "complaint": {"get_order", "get_low_reviews", "list_actions"},
    "seller": {"get_seller_stats", "get_kpi_summary", "get_state_stats", "list_actions"},
    "report": {"get_kpi_summary", "get_state_stats", "find_late_orders", "get_low_reviews"},
    "executor": {"record_action"},
}


@asynccontextmanager
async def mcp_tools():
    async with MCPAdapter(CONFIG) as adapter:
        yield {t.name: t for t in await adapter.list_tools()}


def tools_for(role: str, all_tools: dict) -> list:
    allowed = ALLOWLISTS[role]
    missing = allowed - all_tools.keys()
    if missing:
        raise RuntimeError(f"MCP server is missing tools for '{role}': {missing}")
    return [all_tools[name] for name in sorted(allowed)]