import json
import os

from langchain.agents import create_agent
from state import SpecialistReport

SHARED_RULES = """

Output language:
- Write summary, reason and details in English.
- Only customer message text is in Brazilian Portuguese."""

def build_specialist(llm, tools, system_prompt):
    return create_agent(llm, tools, system_prompt=system_prompt + SHARED_RULES,
                        response_format=SpecialistReport)


async def run_specialist(agent, task: str) -> dict:
    result = await agent.ainvoke({"messages": [{"role": "user", "content": task}]})
    if os.getenv("DEBUG_TRACE"):
        for m in result["messages"]:
            if m.type == "ai" and m.tool_calls:
                for tc in m.tool_calls:
                    print(f"  -> {tc['name']}({json.dumps(tc['args'], ensure_ascii=False)[:400]})")
            elif m.type == "tool":
                print(f"  <- {m.name}: {str(m.content)[:200]}")
            elif m.type == "ai" and m.text:
                print(f"  [ai] {m.text[:600]}")
    return result["structured_response"].model_dump()