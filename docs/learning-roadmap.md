# Learning Roadmap — Refund Decision Agent (v1)

Companion to [decision-matrix.md](decision-matrix.md) and the project summary. This maps the project's
existing **Next Steps** sequence to what you need to learn at each stage, a hands-on deliverable to prove
you learned it, and a time estimate.

## Assumptions

- You're comfortable with core Python but new (or rusty) on FastAPI, SQLAlchemy, Docker, LangGraph, and
  multi-agent orchestration specifically.
- Portfolio/learning project goal (per earlier decision) — optimizing for a working, explainable, well-tested
  system over enterprise-grade completeness.
- Pace basis: **4 focused hours/day.**

## Phase Plan

| # | Phase | Maps to Next Step | What you'll learn | Hands-on deliverable | Est. hours |
|---|---|---|---|---|---|
| 0 | Domain grounding | (groundwork) | D2C order/payment/return lifecycle, return-fraud patterns, why explainability is a compliance requirement | Already underway via `decision-matrix.md`; skim 2-3 more real return policies (Myntra, Nykaa) for pattern variety | 8–10 |
| 1 | PRD | PRD | Turning the Decision Matrix + summary into scoped requirements, success metrics, non-goals | `docs/prd.md` | 6–10 |
| 2 | Architecture | Architecture | System design basics: service boundaries, sync vs. async calls, sequence diagrams, where the LLM sits vs. the rule engine | `docs/architecture.md` + a diagram of Coordinator → specialist agents → services | 10–15 |
| 3 | Database Design | Database Design | Relational modeling, SQLAlchemy ORM, Alembic migrations, transactions & idempotency (critical — never double-refund) | `docs/db-design.md` + SQLAlchemy models + first migration | 15–20 |
| 4 | API Design | API Design | FastAPI: async endpoints, Pydantic validation, dependency injection, OpenAPI spec generation | `docs/api-spec.md` + FastAPI skeleton with stub routes | 15–20 |
| 5 | Policy Engine | Policy Engine | Turning `decision-matrix.md`'s table into deterministic, config-driven code (not if/elif spaghetti) — this is your audit backbone, no LLM here | `policy_engine/` module + one Pytest case per decision-table row | 15–20 |
| 6 | Mock Services | Mock Services | Building 8 small FastAPI services (Order, Payment, Customer, Logistics, Inventory, Fraud, Policy, Audit) + Docker Compose to run them together | `services/*` + `docker-compose.yml` | 25–35 |
| 7 | AI Orchestration | AI Orchestration | LangGraph fundamentals (state graphs, conditional routing), the Coordinator/supervisor pattern, tool calling into your mock services, forcing structured output (Decision/Confidence/Evidence/Reasoning/Next Action), guardrails so the LLM never overrides the Policy Engine | `agents/` (Coordinator + 10 specialist agents) producing a real explainable decision end-to-end | 40–55 |
| 8 | Testing hardening | (cross-cutting) | Integration tests across services + agent flows, golden-scenario regression tests for the decision table | Full `pytest` suite, one test per Decision Table row + edge cases | 15–20 |
| 9 | CI/CD | (cross-cutting) | GitHub Actions: run lint/tests on every PR | `.github/workflows/ci.yml` | 5–8 |
| 10 | Streamlit dashboard | (cross-cutting) | Building a Manual Review queue UI + a demo UI for submitting refund requests and watching the agent reason live | `dashboard/` Streamlit app | 15–20 |
| 11 | Integration, polish, demo | (wrap-up) | End-to-end walkthrough, README, fixing rough edges found by using it yourself | Recorded/live demo covering several decision-table branches | 15–20 |

**Total: ~185–255 hours.**

## Time Estimate at 4 Hours/Day

| Pace | Hours/week | Total calendar time |
|---|---|---|
| Weekdays only (5 days/week) | 20 hrs/wk | **~9–13 weeks (≈2.5–3 months)** |
| Every day (7 days/week) | 28 hrs/wk | ~6.5–9 weeks (≈1.5–2 months) |

**Realistic planning number: budget 3 months at a weekday-only pace.** The range exists because Phase 7
(AI Orchestration) is genuinely the hardest, least-predictable part — LangGraph's learning curve plus
debugging multi-agent tool-calling issues can easily eat the high end of that estimate, especially the
first time you build something like this.

## Recommended Path: Thin Vertical Slice First

Don't build all 8 services and all 11 policy areas before touching AI orchestration — that back-loads the
hardest, most uncertain part of the project until you're 15+ weeks in. Instead:

1. **Weeks 1–3:** Do Phases 0–4 at reduced scope — PRD, architecture, DB design, and API design for
   **one policy area only** (e.g. Return Window + Evidence Validation) and **two mock services** (Order,
   Payment).
2. **Weeks 3–5:** Build the Policy Engine for just that one policy area, then wire up a single LangGraph
   flow: Coordinator → Order Agent → Policy Agent → Decision Agent → explainable output. This gets you an
   ugly-but-real end-to-end demo in ~4–5 weeks instead of ~13.
3. **Weeks 5–13:** Expand breadth — remaining services, remaining policy areas, remaining agents, Streamlit
   dashboard, testing/CI hardening — now that the riskiest unknown (does the agent orchestration actually
   work end-to-end) is already de-risked.

This also gives you a demoable artifact much earlier, which matters for a portfolio project — "I have a
working thin slice" beats "I'm 80% done building infrastructure with nothing running yet."

## Risk Factors That Could Extend the Timeline

- **LangGraph/multi-agent debugging** — tool-calling failures, state management bugs, and prompt
  reliability issues are the most common time sinks in agent projects; budget slack here specifically.
- **Scope creep on mock services** — it's tempting to make the mock services "too real" (full auth, real
  payment gateway simulation, etc.). Keep them minimal — they exist to feed the Policy Engine and Agents
  realistic data, not to be production services themselves.
- **Perfectionism on the Policy Engine** — the Decision Matrix will keep evolving as you build; don't
  block Phase 6/7 waiting for it to be "final." Version it (see `decision-matrix.md` §8 decisions log
  pattern) and keep moving.
- **Days you don't get to 4 hours** — the estimate assumes consistent focused time; realistically build in
  a ~15-20% buffer for lower-energy days, which the ranges above already lean toward on their high end.

## Version Control & GitHub Plan

The repo is being built locally first and pushed to GitHub as it goes — plan for that from the start
rather than bolting it on later.

**Repo hygiene, set up now (done as of this doc):**
- `git init` locally, `.gitignore` covering Python artifacts, `.env`/secrets, local DB files, and
  `flipkart-refund.pdf` (third-party copyrighted reference material — keep it local-only, don't publish
  it to a public repo).
- `README.md` with status, doc links, and structure — update its status table as each doc/phase lands,
  since that's the first thing anyone (recruiters, you in 6 months) will read.

**Branching:** trunk-based, since this is a solo project — keep it simple. `main` should always be in a
working/coherent state. Use short-lived branches per phase (`docs/prd`, `feat/db-design`,
`feat/policy-engine`, `feat/mock-services`, `feat/ai-orchestration`, ...) and merge via PR even solo —
self-reviewing your own PR diff catches mistakes, and it gives anyone browsing the repo a clean history
of how the project was built phase by phase, which is a good portfolio signal.

**Commit messages:** use a light Conventional Commits style — `docs:`, `feat:`, `fix:`, `test:`, `chore:`
prefixes. Costs nothing, makes the log skimmable, and is a small but real "this person works cleanly"
signal for anyone reviewing the repo.

**What never gets committed:** `.env`/API keys, local Postgres data, `__pycache__`/`.venv`, and the
Flipkart reference PDF (copyright). If you ever need to share what's in that PDF, reference the *rules
extracted from it* (already done in `decision-matrix.md` §3-4) rather than the file itself.

**CI (GitHub Actions):** don't leave this to Phase 9. Add a minimal workflow (`.github/workflows/ci.yml`)
that runs `pytest` + a linter (e.g. `ruff`) as soon as the first real Python module exists (Phase 5,
Policy Engine) — even a nearly-empty test suite passing on every push is worth more than a perfect CI
config added at the end. Grow it as services/agents land.

**Repo visibility & license:** decide before the first push — a public repo with an MIT (or similar)
license is the standard choice for a portfolio project like this, since the goal is for people to read
and be impressed by it, not to protect proprietary IP.

## Official References (for when you get to each phase)

- FastAPI: https://fastapi.tiangolo.com/
- SQLAlchemy: https://docs.sqlalchemy.org/
- LangGraph: https://langchain-ai.github.io/langgraph/
- Docker: https://docs.docker.com/
- Pytest: https://docs.pytest.org/
- Streamlit: https://docs.streamlit.io/
- GitHub Actions: https://docs.github.com/actions
