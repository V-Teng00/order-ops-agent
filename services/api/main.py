import os
import secrets
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))

from dotenv import load_dotenv

load_dotenv()

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

import runs

API_TOKEN = os.environ["API_TOKEN"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = await create_pool(RedisSettings.from_dsn(os.environ["REDIS_URL"]))
    yield
    await app.state.redis.aclose()


app = FastAPI(title="Order Ops Copilot API", lifespan=lifespan)


def require_token(x_api_token: str | None = Header(None)):
    if not x_api_token or not secrets.compare_digest(x_api_token, API_TOKEN):
        raise HTTPException(401, "Invalid or missing X-API-Token")


auth = [Depends(require_token)]


# ---------- request models ----------
class WebhookEvent(BaseModel):
    type: Literal["late_delivery", "low_review", "seller_check", "daily_report"]
    order_id: str | None = None
    seller_id: str | None = None
    date: str | None = None

    @model_validator(mode="after")
    def required_id(self):
        need = {"late_delivery": "order_id", "low_review": "order_id",
                "seller_check": "seller_id"}.get(self.type)
        if need and not getattr(self, need):
            raise ValueError(f"{self.type} requires {need}")
        return self


class ChatRequest(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]
    decided_by: str = Field(min_length=1, max_length=100)


# ---------- helpers ----------
async def _enqueue_event(event: dict) -> dict:
    thread_id = str(uuid.uuid4())
    runs.create_run(thread_id, event)
    await app.state.redis.enqueue_job("process_event", event, thread_id, _job_id=thread_id)
    return {"thread_id": thread_id, "status": "queued"}


# ---------- health ----------
@app.get("/health")
async def health():
    return {"status": "ok"}


# ---------- triggers ----------
@app.post("/webhook", status_code=202, dependencies=auth)
async def webhook(event: WebhookEvent):
    return await _enqueue_event(event.model_dump(exclude_none=True))


@app.post("/chat", status_code=202, dependencies=auth)
async def chat(req: ChatRequest):
    return await _enqueue_event({"type": "chat", "text": req.text})


# ---------- runs & actions ----------
@app.get("/runs", dependencies=auth)
async def list_runs(limit: int = Query(50, ge=1, le=200)):
    return runs.list_runs(limit)


@app.get("/runs/{thread_id}", dependencies=auth)
async def get_run(thread_id: str):
    run = runs.get_run(thread_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@app.get("/actions", dependencies=auth)
async def list_actions(limit: int = Query(100, ge=1, le=200)):
    return runs.list_actions(limit)


# ---------- approvals ----------
@app.get("/approvals", dependencies=auth)
async def list_approvals():
    return runs.list_pending_approvals()


@app.get("/approvals/orphaned", dependencies=auth)
async def orphaned_approvals():
    return runs.find_orphaned_approvals()


@app.post("/approvals/{thread_id}", status_code=202, dependencies=auth)
async def decide(thread_id: str, body: Decision):
    run = runs.get_run(thread_id)
    if not run:
        raise HTTPException(404, "Run not found")
    if not runs.claim_for_resume(thread_id):
        raise HTTPException(409, f"Run is '{run['status']}', not paused")
    await app.state.redis.enqueue_job("resume_run", thread_id, body.model_dump(),
                                      _job_id=f"resume:{thread_id}")
    return {"thread_id": thread_id, "status": "queued", "decision": body.decision}