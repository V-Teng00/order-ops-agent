from langgraph.graph import END, START, StateGraph
from approval import approval
from executor import make_decision_executor, make_executor

from executor import make_executor
from llm import get_llm
from mcp_client import tools_for
from policy import gate
from router import make_router
from specialists.base import build_specialist, run_specialist
from specialists.complaint import COMPLAINT_PROMPT, complaint_task
from specialists.delivery import DELIVERY_PROMPT, delivery_task
from specialists.report import REPORT_PROMPT, report_task
from specialists.seller import SELLER_PROMPT, seller_task
from state import OpsState

SPECIALISTS = {
    "delivery": (DELIVERY_PROMPT, delivery_task),
    "complaint": (COMPLAINT_PROMPT, complaint_task),
    "seller": (SELLER_PROMPT, seller_task),
    "report": (REPORT_PROMPT, report_task),
}


def _specialist_node(agent, task_fn):
    async def node(state: dict) -> dict:
        return {"report": await run_specialist(agent, task_fn(state["event"]))}
    return node


def build_graph(all_tools: dict, checkpointer=None):
    llm = get_llm()
    g = StateGraph(OpsState)
    g.add_node("router", make_router(llm))

    for name, (prompt, task_fn) in SPECIALISTS.items():
        agent = build_specialist(llm, tools_for(name, all_tools), prompt)
        g.add_node(name, _specialist_node(agent, task_fn))
        g.add_edge(name, "gate")

    g.add_node("gate", gate)
    exec_tools = {t.name: t for t in tools_for("executor", all_tools)}
    g.add_node("executor", make_executor(exec_tools["record_action"]))
    g.add_node("approval", approval)
    g.add_node("apply_decisions", make_decision_executor(exec_tools["decide_action"]))

    g.add_edge(START, "router")
    g.add_conditional_edges("router", lambda s: s["route"], {n: n for n in SPECIALISTS})
    g.add_edge("gate", "executor")
    g.add_conditional_edges("executor",
                            lambda s: "approval" if s.get("pending") else END,
                            {"approval": "approval", END: END})
    g.add_edge("approval", "apply_decisions")
    g.add_edge("apply_decisions", END)
    return g.compile(checkpointer=checkpointer)