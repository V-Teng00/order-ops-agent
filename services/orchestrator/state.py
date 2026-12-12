import operator
from typing import Annotated, Literal, TypedDict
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
    proposed_actions: list[Action] = Field(
        description="Every action required by the action rules. Use [] only if the rules require none.")
    category: Literal["late", "missing_item", "wrong_item", "defective", "not_as_described",
                      "no_response", "other", "not_applicable"] = Field(
        description="Complaint category; 'not_applicable' for non-complaint specialists")
    details: str | None = Field(description="Longer markdown body for reports; null otherwise")


class OpsState(TypedDict, total=False):
    event: dict                 # input: {"type": ..., "order_id": ..., "text": ...}
    route: str                  # set by router
    route_method: str           # "rule" or "llm"
    report: dict                # SpecialistReport as dict
    auto_actions: list[dict]    # set by gate
    needs_approval: list[dict]  # set by gate
    executed: list[dict]        # set by executor
    pending: list[dict]
    decision: dict              # human's answer from the interrupt
    decided: list[dict]         # actions after approve/reject
    errors: Annotated[list[dict], operator.add]