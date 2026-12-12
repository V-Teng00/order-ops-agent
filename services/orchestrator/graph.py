from langgraph.graph import END, START, StateGraph

from executor import make_executor
from llm import get_llm
from mcp_client import tools_for
from policy import gate
from router import make_router
from specialists.base import build_specialist, run_specialist
from specialists.delivery import DELIVERY_PROMPT, delivery_task
from state import OpsState


def build_graph(all_tools: dict, checkpointer=None):
    llm = get_llm()
    delivery_agent = build_specialist(llm, tools_for("delivery", all_tools), DELIVERY_PROMPT)
    record_action = tools_for("executor", all_tools)[0]

    async def delivery(state: dict) -> dict:
        return {"report": await run_specialist(delivery_agent, delivery_task(state["event"]))}

    def not_implemented(state: dict) -> dict:
        return {"report": {"summary": f"Specialist '{state['route']}' not built yet (Step 4c).",
                           "root_cause": "not_applicable", "proposed_actions": []}}

    g = StateGraph(OpsState)
    g.add_node("router", make_router(llm))
    g.add_node("delivery", delivery)
    g.add_node("not_implemented", not_implemented)
    g.add_node("gate", gate)
    g.add_node("executor", make_executor(record_action))

    g.add_edge(START, "router")
    g.add_conditional_edges("router", lambda s: s["route"], {
        "delivery": "delivery",
        "complaint": "not_implemented",
        "seller": "not_implemented",
        "report": "not_implemented",
    })
    g.add_edge("delivery", "gate")
    g.add_edge("gate", "executor")
    g.add_edge("executor", END)
    g.add_edge("not_implemented", END)

    return g.compile(checkpointer=checkpointer)