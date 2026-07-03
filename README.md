# Refund Decision Agent

An AI-orchestrated, explainable refund decision system for D2C e-commerce. A Coordinator agent and a set
of specialist agents (Order, Payment, Customer, Logistics, Inventory, Fraud, Policy, Decision, Audit,
Notification) work together to evaluate refund requests against a deterministic policy engine and produce
a decision with full reasoning — not a black-box "the AI approved it."

**Design principle:** the LLM orchestrates, summarizes evidence, and explains — it never decides policy
outcomes itself. All approve/reject/exchange/replace logic is deterministic, config-driven, and auditable.
See [docs/decision-matrix.md](docs/decision-matrix.md) for why.

## Status

🚧 **In progress.** Docs-first build, now writing real code — see [Documentation](#documentation) below
for what's done and what's next.

## Vision

See [Refund_Decision_Agent_Project_Summary.md](Refund_Decision_Agent_Project_Summary.md) for the full
vision, business goals, workflow, core services, agent roster, and decision outcomes.

## Tech Stack

Python · FastAPI · LangGraph · PostgreSQL · SQLAlchemy · Docker · Streamlit · Pytest · GitHub Actions

## Documentation

| Doc | Purpose | Status |
|---|---|---|
| [Project Summary](Refund_Decision_Agent_Project_Summary.md) | Vision, goals, workflow, agents, outcomes | ✅ |
| [Decision Matrix](docs/decision-matrix.md) | Policy-area checks, category rules, decision table, hard rules | ✅ v1 |
| [Learning Roadmap](docs/learning-roadmap.md) | Phase-by-phase build/learning plan with time estimates | ✅ v1 |
| [Agent Design](docs/agent-design.md) | Agent roster, LLM-vs-tool split, orchestration pattern, MVP subset | ✅ v1 |
| [PRD](docs/prd.md) | Scoped requirements, success metrics, MVP scope, non-goals | ✅ v1 |
| [Architecture](docs/architecture.md) | Service boundaries, sequence diagrams, deployment view | ✅ v1 |
| [Database Design](docs/db-design.md) | Schema, SQLAlchemy models, Alembic migrations | ✅ v1 |
| [API Design](docs/api-spec.md) | Endpoint specs, schemas, error conventions | ✅ v1 |

## Project Structure

```
docs/                          # Planning & design docs (see table above)
common/db.py                   # Shared SQLAlchemy Base/engine/session (connection scaffolding only)
common/errors.py                # Shared {error_code, message} HTTPException helper (api-spec.md §1)
services/
  order_service/app/            # models.py, schemas.py, main.py (FastAPI app) — fully implemented
  payment_service/app/          # models.py, schemas.py, main.py (FastAPI app) — fully implemented
  refund_api/app/                # models.py, schemas.py, main.py — decision queue implemented;
                                   # POST /refund-requests returns 501 until Policy Engine + Agents exist
alembic/                        # Migrations — versions/0001_initial_schema.py creates all 4 tables
agents/                         # LangGraph Coordinator + specialist agents — not yet built
policy_engine/                  # Deterministic, config-driven rule evaluator — not yet built
dashboard/                      # Streamlit ops/demo UI — not yet built
tests/                          # Pytest suite — not yet built
.github/workflows/               # CI — not yet built
```

## Getting Started

No live database yet, but the FastAPI apps run and serve interactive docs:
```bash
python -m venv .venv
.venv/Scripts/activate       # .venv\Scripts\Activate.ps1 on PowerShell
pip install -r requirements.txt
pip install -e .              # installs common/ and services/ as importable packages, repo-root-independent
cp .env.example .env         # fill in DATABASE_URL, ANTHROPIC_API_KEY once you have them
alembic history               # confirms migrations are recognized (no DB connection needed)

# Run any service and browse its interactive API docs at http://localhost:8001/docs
uvicorn services.order_service.app.main:app --port 8001 --reload
```
Endpoints that touch the database will error without Postgres running — that lands in the Mock Services
phase, along with `alembic upgrade head` and Docker Compose. See
[Learning Roadmap](docs/learning-roadmap.md) for the full build sequence.

## License

[MIT](LICENSE)
