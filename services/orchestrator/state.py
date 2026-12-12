from typing import Literal, TypedDict
from pydantic import BaseModel, Field


class Action(BaseModel):
    action_type: Literal["customer_message", "flag_seller", "refund"]
    reason: str = Field(description="Why this action, citing evidence")
    order_id: str | None = None
    seller_id: str | None = None
    amount: float | None = Field(None, description="Refund amount in BRL (refunds only)")
    message: str | None = Field(None, description="Customer message text (customer_message only)")


class SpecialistReport(BaseModel):
    summary: str = Field(description="Findings in 2-4 sentences, with IDs and numbers")
    root_cause: Literal["seller", "carrier", "product", "customer_service",
                        "data_issue", "unknown", "not_applicable"]
    proposed_actions: list[Action] = Field(default_factory=list)


class OpsState(TypedDict, total=False):
    event: dict                 # input: {"type": ..., "order_id": ..., "text": ...}
    route: str                  # set by router
    route_method: str           # "rule" or "llm"
    report: dict                # SpecialistReport as dict
    auto_actions: list[dict]    # set by gate
    needs_approval: list[dict]  # set by gate
    executed: list[dict]        # set by executor
    pending: list[dict]
    errors: list[dict]