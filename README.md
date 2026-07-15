# Refund Decision Agent

[![CI](https://github.com/piyushranjanjsr62-svg/Refund-Decision-Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/piyushranjanjsr62-svg/Refund-Decision-Agent/actions/workflows/ci.yml)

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
| [Decision Matrix](docs/decision-matrix.md) §10 | v1 Policy Engine implementation mapping | ✅ v1 |
| [Agent Design](docs/agent-design.md) §9 | v1 AI Orchestration implementation mapping | ✅ v1 |

## Project Structure

```
docs/                          # Planning & design docs (see table above)
common/db.py, errors.py, idempotency.py   # Shared scaffolding (connection, error format, claim-hash)
services/
  order_service/app/            # models.py, schemas.py, main.py (FastAPI app) — fully implemented
  payment_service/app/          # models.py, schemas.py, main.py (FastAPI app) — fully implemented
  refund_api/app/                # fully implemented - POST /refund-requests runs the real agent
                                   # graph; evidence-resubmission re-runs it against the stored decision
policy_engine/                  # Deterministic rule evaluator (decision-matrix.md §10) — fully
                                   # implemented + tested, zero framework dependencies by design
agents/                         # LangGraph pipeline (agent-design.md §9): fetch_order_item +
                                   # fetch_payment fan out, run_policy, make_decision (the only LLM call)
alembic/                        # Migrations — 0001 initial schema, 0002 adds 'replacement' outcome
tests/policy_engine/, tests/agents/   # 32 tests total, no live infrastructure required
dashboard/                      # Streamlit ops/demo UI — not yet built
.github/workflows/ci.yml         # GitHub Actions: ruff lint + full pytest suite on every push/PR
```

## Getting Started

No live database yet, but the FastAPI apps run and the Policy Engine + agent graph are fully testable:
```bash
python -m venv .venv
.venv/Scripts/activate       # .venv\Scripts\Activate.ps1 on PowerShell
pip install -r requirements.txt
pip install -e .              # installs common/, services/, policy_engine/, agents/ as importable packages
cp .env.example .env         # fill in DATABASE_URL, ANTHROPIC_API_KEY once you have them
alembic history               # confirms migrations are recognized (no DB connection needed)

pytest tests/ -v   # 32 tests, no infrastructure required — HTTP and the LLM are both mocked

# Run any service and browse its interactive API docs at http://localhost:8001/docs
uvicorn services.order_service.app.main:app --port 8001 --reload
```
`POST /refund-requests` will error without Postgres (and Order/Payment services) actually running, and
without a real `ANTHROPIC_API_KEY` — that lands in the Mock Services phase, along with
`alembic upgrade head` and Docker Compose. See [Learning Roadmap](docs/learning-roadmap.md) for the full
build sequence.

## License

[MIT](LICENSE)
