# Order Ops Copilot

An event-driven multi-agent system that automates e-commerce operations on the real [Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (~100k orders).

## Summary

Operations teams spend their day on late deliveries, angry reviews, underperforming sellers and refund decisions. Order Ops Copilot takes these events through an API and routes each one to a specialist AI agent. The agent investigates using governed data tools and proposes actions. Low-risk actions, such as customer messages, run automatically. **Refunds pause the workflow until a human approves or rejects them**, and the pause survives process and container restarts.

**Highlights**
- **4 specialist agents** (delivery, complaint, seller, report): each has its own prompt, tool allowlist and structured output
- **Custom MCP server** as the only data access layer: narrow, validated, row-capped tools, with no raw SQL exposed to the model
- **Three safety layers**, each verified by deterministic tests: the LLM proposes, code executes
- **Durable human-in-the-loop** with LangGraph `interrupt` and a Postgres checkpointer
- **Async by design**: the API responds in ~11 ms, and a background worker runs up to 4 agent runs concurrently
- **Full audit trail** of every action, decision, approver and timestamp
- **Prompt-injection tested**: a malicious review asking for a R$5,000 refund was caught, and server-side caps would block it even if approved

## Tech Stack

| Layer | Technology |
|---|---|
| LLM | Claude (Anthropic API) |
| Agent orchestration | LangGraph (StateGraph, `interrupt`, `AsyncPostgresSaver`), LangChain (`create_agent`) |
| Tool protocol | MCP Python SDK 2.x (streamable HTTP), `langchain.mcp` |
| API | FastAPI, Pydantic |
| Queue & worker | Redis 7, arq |
| Database | PostgreSQL 16, SQLAlchemy |
| Ops console | Streamlit |
| Deployment | Docker, Docker Compose |
| Data | Olist dataset (Kaggle): ETL with pandas |

## Architecture

```mermaid
flowchart TD
    U[Ops console / webhook client] -->|POST, 202 in ~11 ms| API[FastAPI]
    API --> Q[(Redis queue)]
    Q --> W[Worker]
    W --> R{Router}
    R -->|late_delivery| D[Delivery investigator]
    R -->|low_review| C[Complaint handler]
    R -->|seller_check| S[Seller analyst]
    R -->|daily_report| P[Report writer]
    R -.->|chat: LLM classifies| D & C & S & P
    D & C & S & P --> G[Policy gate]
    G --> X[Executor]
    X -->|low-risk actions| E1([Completed])
    X -->|refunds| A[Approval pause]
    A -. state saved in Postgres .-> H((Human approves or rejects))
    H --> AD[Apply decision] --> E2([Completed])
    D & C & S & P -. read-only tools .-> M[MCP server]
    X & AD -. write tools .-> M
    M --> DB[(Postgres)]
```

**How a request flows**
1. **Trigger:** a webhook event (`late_delivery`, `low_review`, `seller_check`, `daily_report`) or a free-text chat question arrives at the API, which queues it and returns a `thread_id` immediately.
2. **Route:** typed events are routed by rules; only free-text chat uses the LLM to pick a specialist.
3. **Investigate:** the specialist agent calls read-only MCP tools and returns a structured report with proposed actions.
4. **Gate:** plain Python policy decides what runs automatically and what needs a human.
5. **Approve:** refunds, data-quality cases and messages mentioning money pause until a human decides in the ops console.

**Safety layers**
| Layer | Enforces |
|---|---|
| **1. Tool allowlist** | Agents only receive read tools, so they can propose but never act |
| **2. Policy gate** | Code decides what is automatic; each specialist can only propose its own action types |
| **3. Server validation** | Refunds are capped at the amount paid; duplicate actions and second decisions are rejected |

**Services** (Docker Compose): `api` · `worker` · `mcp` (internal only) · `console` · `postgres` · `redis`

```bash
docker compose up -d --build
docker compose --profile seed run --rm seed   # first run: load Olist data
```
Console: http://localhost:8501 · API docs: http://localhost:8000/docs