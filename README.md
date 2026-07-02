# Refund Decision Agent

An AI-orchestrated, explainable refund decision system for D2C e-commerce. A Coordinator agent and a set
of specialist agents (Order, Payment, Customer, Logistics, Inventory, Fraud, Policy, Decision, Audit,
Notification) work together to evaluate refund requests against a deterministic policy engine and produce
a decision with full reasoning — not a black-box "the AI approved it."

**Design principle:** the LLM orchestrates, summarizes evidence, and explains — it never decides policy
outcomes itself. All approve/reject/exchange/replace logic is deterministic, config-driven, and auditable.
See [docs/decision-matrix.md](docs/decision-matrix.md) for why.

## Status

🚧 **Planning phase.** Docs-first build — see [Documentation](#documentation) below for what's done and
what's next.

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
| PRD | Scoped requirements, success metrics, non-goals | ⏳ next |
| Architecture | Service boundaries, sequence diagrams, agent topology | ⏳ |
| Database Design | Schema, migrations | ⏳ |
| API Design | Endpoint specs (OpenAPI) | ⏳ |

## Project Structure

```
docs/                   # Planning & design docs (see table above)
services/                # Mock backend services (Order, Payment, Fraud, ...) — not yet built
agents/                  # LangGraph Coordinator + specialist agents — not yet built
policy_engine/           # Deterministic, config-driven rule evaluator — not yet built
dashboard/                # Streamlit ops/demo UI — not yet built
tests/                    # Pytest suite — not yet built
.github/workflows/        # CI — not yet built
```

## Getting Started

Not runnable yet — this section will be filled in once the mock services and policy engine land (see
[Learning Roadmap](docs/learning-roadmap.md) for the build sequence).

## License

[MIT](LICENSE)
