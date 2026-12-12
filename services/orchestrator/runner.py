async def execute(graph, graph_input, thread_id: str) -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    result = await graph.ainvoke(graph_input, config=config)
    interrupts = result.pop("__interrupt__", None)
    return {
        "status": "paused" if interrupts else "completed",
        "approval_request": interrupts[0].value if interrupts else None,
        "state": result,
    }