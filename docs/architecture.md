# Architecture — Refund Decision Agent (v1)

Companion to [prd.md](prd.md) (what we're building), [agent-design.md](agent-design.md) (how the agents
coordinate), and [decision-matrix.md](decision-matrix.md) (the policy logic). This doc covers the
system-level blueprint: what processes run, how they're deployed, and how data flows between them.

## 1. System Context Diagram

```
                        ┌─────────────────────┐
   Customer/Reviewer ──▶│  Streamlit Dashboard │
                        └──────────┬───────────┘
                                   │ HTTP (REST)
                                   ▼
                        ┌─────────────────────────────────────────┐
                        │           Refund API (FastAPI)           │
                        │  ┌─────────────────────────────────────┐ │
                        │  │  LangGraph Agent Runtime             │ │
                        │  │  Coordinator → Order/Payment (tools) │ │
                        │  │            → Policy Engine (in-proc) │ │
                        │  │            → Decision (LLM)          │ │
                        │  └─────────────────────────────────────┘ │
                        └───────┬───────────────────┬───────────────┘
                        HTTP    │                    │  HTTP
                        ▼       ▼                    ▼
                 ┌───────────┐ ┌───────────┐   ┌──────────────┐
                 │  Order    │ │  Payment  │   │  Anthropic   │
                 │  Service  │ │  Service  │   │  Claude API  │
                 │ (FastAPI) │ │ (FastAPI) │   │  (external)  │
                 └─────┬─────┘ └─────┬─────┘   └──────────────┘
                       │             │
                       ▼             ▼
                 ┌───────────────────────┐
                 │   PostgreSQL           │
                 │ (orders, payments,     │
                 │  decisions tables)     │
                 └───────────────────────┘
```

## 2. Component Breakdown

| Component | Responsibility | Tech | Talks to |
|---|---|---|---|
| Streamlit Dashboard | Submit a refund claim; view decision output; Manual Review queue | Streamlit | Refund API (HTTP) |
| Refund API | Public entrypoint (`POST /refund-requests`); hosts and runs the LangGraph graph | FastAPI + LangGraph | Order Service, Payment Service, Anthropic API, Postgres (decisions table) |
| Policy Engine | Deterministic rule evaluation against `decision-matrix.md` | Plain Python module, **in-process** — not a separate service | Called directly by the Refund API's Policy Agent node |
| Order Service | Mock order data (category, delivery date, prior refunds) | FastAPI | Postgres (orders table) |
| Payment Service | Mock payment data (amount, method, capture status) | FastAPI | Postgres (payments table) |
| PostgreSQL | Single instance, separate tables per domain | Postgres via SQLAlchemy | Order Service, Payment Service, Refund API |

## 3. Key Decisions (with rationale)

**D1 — Combined API + Agent Runtime, not a separate "agent service."** The Refund API and the LangGraph
orchestration run in the *same* FastAPI process. Splitting them into two services would mean an extra
network hop and an extra container for no real benefit at this scale — the LangGraph graph is invoked as
a Python function call within the same request handler that received the customer's claim. Revisit this
only if you ever need to scale the agent runtime independently of the public API (not a v1 concern).

**D2 — One shared PostgreSQL instance, separate tables per domain (not DB-per-service).** Real
microservice architectures isolate each service's database for independent scaling/deployment. For a
local, mocked v1, that's pure overhead — one Postgres container with an `orders` table, a `payments`
table, and a `decisions` table is simpler to run, migrate, and seed. Each mock service still only reads/
writes its own tables (Order Service never touches `payments`), so the *logical* separation that matters
for learning the pattern is preserved — just not the physical container separation.

**D3 — Synchronous HTTP (REST) between components, not a message queue.** A refund decision needs
Order + Payment data *before* it can proceed — this is inherently a request/response flow, not a
fire-and-forget event. Message queues (Kafka/RabbitMQ) earn their complexity when you need decoupling,
retries-at-scale, or multiple consumers per event — none of which apply to a single-user local demo.
Synchronous FastAPI-to-FastAPI calls (via `httpx`) are simpler to trace and debug while learning.

**D4 — Policy Engine is a Python module, never an HTTP call.** Even though `agent-design.md` lists
"Policy" as an agent, it must never be a network call the LLM could route around or fail to call
correctly — it's imported and invoked directly by the Coordinator's graph node, in-process, so it's
always evaluated and always deterministic.

## 4. Data Flow — Happy Path (Approve Refund)

1. Customer submits a claim via Streamlit → `POST /refund-requests {order_id, claim_text}` to Refund API.
2. Refund API starts a LangGraph run. **Coordinator** node classifies `claim_text` → `claim_type: damaged`.
3. Coordinator fans out: calls `GET order-service/orders/{order_id}` and `GET payment-service/payments/
   {order_id}` concurrently (both are read-only, independent — safe to parallelize).
4. Results merged into a shared `RefundRequestState` (LangGraph state object) with fields matching
   `decision-matrix.md` §2 (`order_valid`, `payment_valid`, `category_returnable`, `within_window`, etc.)
5. **Policy Engine** (in-process function call, not a graph "agent" hop over HTTP) evaluates the state
   against the decision table → returns matched row + outcome.
6. **Decision** node (LLM call to Claude) synthesizes the outcome + evidence into the Explainable Output.
7. Refund API writes the decision to the `decisions` table and returns the response to Streamlit.
8. Streamlit renders Decision/Confidence/Evidence/Reasoning/Next Action to the user.

**Manual Review path** differs at step 7: the decision is written with `status: pending_review` instead
of `resolved`, and the Streamlit review queue polls `GET /refund-requests?status=pending_review` for a
human to act on.

## 5. Configuration & Secrets

All config via environment variables, loaded from `.env` (gitignored) locally and injected via
`docker-compose.yml`:

```
ANTHROPIC_API_KEY=       # Claude API key — Coordinator + Decision agents
DATABASE_URL=            # postgresql://... — shared by all 3 FastAPI services
ORDER_SERVICE_URL=       # http://order-service:8000 (Docker network hostname)
PAYMENT_SERVICE_URL=     # http://payment-service:8000
```

## 6. Error Handling (v1 scope)

- Order/Payment service calls: 5-second timeout, no retry (mock services are always up locally) —
  a timeout surfaces as `Manual Review` with reasoning "unable to verify order/payment data," never a
  silent failure or a guessed decision.
- Policy Engine errors (e.g. missing required fact): hard-stop, no decision returned — matches
  `decision-matrix.md`'s hard-rules principle that the system never guesses on policy.
- LLM call failures (Decision node): one retry, then fall back to `Manual Review` with the raw evidence
  attached — a human can still act even if the explanation-writing step fails.

## 7. Deployment View (`docker-compose.yml` services)

| Service | Port | Depends on |
|---|---|---|
| `postgres` | 5432 | — |
| `order-service` | 8001 | postgres |
| `payment-service` | 8002 | postgres |
| `refund-api` | 8000 | postgres, order-service, payment-service |
| `dashboard` (Streamlit) | 8501 | refund-api |

## 8. Mapping to PRD Non-Functional Requirements

| NFR (from prd.md §6) | How this architecture satisfies it |
|---|---|
| Explainability | Decision node always runs last, always produces the full template — enforced by the graph structure, not optional |
| Determinism of policy logic | D4 — Policy Engine is a pure in-process function, no LLM in the loop |
| Idempotency | `decisions` table keyed on `(order_id, claim_hash)`; a duplicate submission returns the existing decision instead of re-running the graph |
| Testability | Each FastAPI service testable independently via `TestClient`; Policy Engine testable as pure functions with no HTTP/DB dependency |
| Local reproducibility | Single `docker-compose up`, only external dependency is the Anthropic API call itself |

## 9. Decisions Log

D1 (combined API + agent runtime) and D2 (shared Postgres instance, separate tables) confirmed as
drafted during stakeholder review (2026-07-03) — no simpler/more-realistic alternative was preferred.

## 10. Open Questions for DB Design Stage

- Exact column list for `orders`, `payments`, `decisions` tables (next doc).
- How `claim_hash` is computed for idempotency (order_id + normalized claim text? order_id + claim_type?).
- Migration tool setup — Alembic, initialized against the shared Postgres instance from D2.
