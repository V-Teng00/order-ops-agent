from langchain.agents import create_agent
from state import SpecialistReport


def build_specialist(llm, tools, system_prompt):
    return create_agent(llm, tools, system_prompt=system_prompt,
                        response_format=SpecialistReport)


async def run_specialist(agent, task: str) -> dict:
    result = await agent.ainvoke({"messages": [{"role": "user", "content": task}]})
    return result["structured_response"].model_dump()