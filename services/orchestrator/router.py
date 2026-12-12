from typing import Literal
from pydantic import BaseModel

EVENT_ROUTES = {
    "late_delivery": "delivery",
    "low_review": "complaint",
    "seller_check": "seller",
    "daily_report": "report",
}


class RouteDecision(BaseModel):
    route: Literal["delivery", "complaint", "seller", "report"]
    reason: str


ROUTER_PROMPT = """Classify an e-commerce operations request into ONE specialist:
- delivery: a specific order's delay, shipping or delivery status
- complaint: customer reviews, complaints, dissatisfaction
- seller: a seller's performance or whether to act on a seller
- report: KPIs, trends, summaries, comparisons across periods or regions"""


def make_router(llm):
    classifier = llm.with_structured_output(RouteDecision, method="json_schema")

    async def router(state: dict) -> dict:
        event = state["event"]
        if event["type"] in EVENT_ROUTES:                       # structured event: rules
            return {"route": EVENT_ROUTES[event["type"]], "route_method": "rule"}
        if event["type"] != "chat":
            raise ValueError(f"Unknown event type: {event['type']}")

        decision = await classifier.ainvoke(                    # free text: LLM
            [{"role": "system", "content": ROUTER_PROMPT},
             {"role": "user", "content": event["text"]}])
        return {"route": decision.route, "route_method": "llm"}

    return router