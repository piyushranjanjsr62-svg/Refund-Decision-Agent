# PRD — Refund Decision Agent (v1)

Companion to [decision-matrix.md](decision-matrix.md) (policy logic), [agent-design.md](agent-design.md)
(system design), and [learning-roadmap.md](learning-roadmap.md) (build sequence & timeline). This doc
draws the line around what "v1 done" means.

## 1. Problem Statement

D2C brands process refund/return requests largely through manual CS review: slow (hours-to-days),
inconsistent (outcome depends on which agent handles it), and vulnerable to fraud patterns a human
reviewing one case at a time can't see. This project builds an AI-orchestrated agent that gathers the
same evidence a human would, applies policy consistently, and produces a decision with a full written
explanation — reducing manual effort on clear-cut cases while keeping humans in the loop for ambiguous
or high-risk ones.

**Why this project, specifically (portfolio framing):** demonstrates a governed multi-agent AI system
where the LLM orchestrates and explains but a deterministic policy engine decides — a design pattern
directly relevant to real "AI agent in a regulated workflow" roles, not just an LLM chatbot demo.

## 2. Goals & Success Metrics

Since there's no real traffic, "success" is measured against a test scenario set, not live KPIs.

| Goal | Metric | Target (v1) |
|---|---|---|
| Correct decisions | % of test scenarios where the agent's decision matches the expected row in `decision-matrix.md` | 100% on the MVP's covered rows (see §4) |
| Explainability | % of decisions with a complete Decision/Confidence/Evidence/Reasoning/Next Action output | 100% |
| Traceability | % of decisions with a full audit trace (which agents ran, what they returned) | 100% (once Audit agent lands) |
| Latency | Time from request submitted to decision returned (excluding human review cases) | Documented for the demo, no hard SLA in v1 — this is a learning project, not a production SLA commitment |
| Test coverage | Policy Engine unit tests | 1 test per decision-table row in scope |
| Demoable | A working end-to-end flow a reviewer can watch (Streamlit) | 1 recorded/live walkthrough covering ≥3 distinct outcomes (e.g. Approve, Request Evidence, Manual Review) |

## 3. Users / Personas

| Persona | Interacts via | Needs |
|---|---|---|
| **Customer** | Streamlit demo UI (stand-in for a real storefront return flow) | Submit a refund claim, see a clear decision + reason, know what happens next |
| **CS / Ops reviewer** | Streamlit review queue | See flagged cases (Manual Review / Fraud Investigation / exception requests) with full evidence, approve/reject with a reason, have that logged |
| **You (builder/reviewer)** | Code, docs, demo | A working system that demonstrates the architecture cleanly for a portfolio audience |

## 4. Scope — v1 (MVP / Thin Vertical Slice)

Per `learning-roadmap.md`'s recommended build order and `agent-design.md`'s MVP subset. v1 covers **one
policy area combination** end-to-end rather than full breadth, to get something real working fast.

**In scope for v1:**
- **Categories:** Apparel/Lifestyle (10-day window, Refund/Replacement/Exchange) and Small Electronics,
  non-flagship (7-day window, Replacement only, defect-gated) — from `decision-matrix.md` §3, chosen to
  exercise the most distinct decision-table branches with only 2 categories.
- **Claim types:** damaged item, wrong item, size/fit exchange, change-of-mind (covers Reject, Request
  Evidence, Exchange, Approve Refund outcomes without needing Fraud/Logistics/Inventory yet).
- **Services (mocked):** Order, Payment only.
- **Agents:** Coordinator, Order (tool), Payment (tool), Policy (tool), Decision (LLM) — the 5-node
  subset from `agent-design.md` §4.
- **Decision outcomes reachable in v1:** Approve Refund, Reject Refund, Exchange, **Replacement**,
  Request Evidence, Manual Review (high-value branch, hardcoded threshold since category p90 pricing
  needs real data — see §7; also covers the `payment_valid=false` data-inconsistency case, see
  `decision-matrix.md` row 1b). **Corrected 2026-07-03:** Replacement was originally scoped out of v1,
  but Small Electronics is configured `allowed_actions=["replacement"]` only (`decision-matrix.md` §3)
  — a clean damaged-electronics claim has nowhere else to resolve to, so Replacement must be in v1.
- **Storage:** PostgreSQL via SQLAlchemy for Order/Payment mock data; decisions logged to a simple table
  (full Audit agent is v2).
- **Interface:** Streamlit form to submit a claim + view the decision output.
- **Testing:** Pytest covering the Policy Engine rules in scope + a couple of integration tests through
  the mock services.
- **CI:** GitHub Actions running the test suite on every push (per `learning-roadmap.md`'s "don't leave
  CI to the end" guidance).

**Explicitly deferred to v2+** (see §6 Out of Scope for the full list): Customer, Logistics, Inventory,
Fraud, Audit, Notification agents; remaining categories; Store Credit and Fraud Investigation outcomes;
category-relative (p90) high-value pricing; the human-approved exception process; real payment/logistics
integrations.

## 5. Functional Requirements

Numbered so they're referenceable in commits/tests (e.g. `FR-3`).

1. **FR-1:** System shall accept a refund request containing an order reference and a free-text claim
   description.
2. **FR-2:** Coordinator shall classify the claim into one of: damaged, wrong-item, size-fit,
   change-of-mind.
3. **FR-3:** System shall retrieve order details (category, delivery date, prior refunds) via the Order
   service/agent.
4. **FR-4:** System shall retrieve payment details (amount, method, capture status) via the Payment
   service/agent.
5. **FR-5:** System shall evaluate the collected facts against the Policy Engine
   (`decision-matrix.md` rules, scoped to §4's in-scope rows) and receive a deterministic outcome.
6. **FR-6:** System shall produce an Explainable Output (Decision, Confidence, Evidence, Reasoning, Next
   Action) for every request, regardless of outcome.
7. **FR-7:** If evidence (photo) is required and missing, system shall return `Request Evidence` and
   accept a follow-up submission that completes the original request (not a brand-new one).
8. **FR-8:** If the computed outcome is `Manual Review`, system shall queue the case (visible in the
   Streamlit review UI) rather than resolving it automatically.
9. **FR-9:** Decisions shall never exceed the captured payment amount (hard rule from
   `decision-matrix.md` §6, enforced in the Policy Engine, tested explicitly).
10. **FR-10:** No duplicate refund shall be issued for an order/item that already has one on record.

## 6. Non-Functional Requirements

- **Explainability:** every decision is traceable to a specific decision-table row — no unexplained
  outcomes.
- **Determinism of policy logic:** the Policy Agent must produce the same output for the same input
  facts every time (no LLM involvement in the decision itself — see `agent-design.md` §1).
- **Idempotency:** re-submitting the same request (e.g. a retried API call) must not create duplicate
  decisions or refunds.
- **Testability:** every decision-table row in scope has a corresponding automated test.
- **Local reproducibility:** the whole v1 slice runs via `docker-compose up` with no external paid
  services required beyond the LLM API call itself.

## 7. Out of Scope for v1

- Customer, Logistics, Inventory, Fraud, Audit, Notification agents (planned for v2, per
  `agent-design.md`).
- Store Credit and Fraud Investigation decision outcomes (need Payment-method-availability logic and
  Fraud scoring respectively, both v2).
- Category-relative (p90) high-value pricing — v1 uses a hardcoded flat threshold per in-scope category
  as a placeholder; real percentile computation needs a larger dataset than v1's 2 categories provide.
- The human-approved exception process (`decision-matrix.md` §6) — v1's hard rejects are final, no
  exception flagging yet.
- Real payment gateway, logistics, or notification integrations — all services remain mocked.
- Authentication/authorization, rate limiting, multi-tenancy — not needed for a local demo.
- Multi-item order handling beyond "each line item is independent" — v1 test scenarios use single-item
  orders for simplicity; the per-line-item decision scope itself is still respected in the data model.

## 8. Assumptions & Constraints

- All data (orders, payments, customers) is synthetic — generated for testing, not real transactions.
- Single currency (₹), single region (India-context policy examples, matching the Flipkart reference).
- Built and run locally; no cloud deployment target for v1 (Docker Compose is sufficient).
- LLM calls go through the Anthropic (Claude) API — API key via `ANTHROPIC_API_KEY` in `.env`, never
  committed (already handled in `.gitignore`). Chosen for strong tool-calling/structured-output support,
  which LangGraph relies on for the Coordinator and Decision agents.

## 9. Milestones

Maps to `learning-roadmap.md`'s "Thin Vertical Slice First" weeks 1–5:

| Milestone | Deliverable | Roadmap phase | Status |
|---|---|---|---|
| M1 | DB models for Order, Payment (2 categories, synthetic seed data) | Phase 3 (scoped) | ✅ schema/models done; seed data not yet written (needs live Postgres, Mock Services phase) |
| M2 | FastAPI mock services for Order, Payment | Phase 4 + 6 (scoped) | ✅ fully implemented, untestable end-to-end until Postgres exists |
| M3 | Policy Engine implementing the in-scope decision-table rows, fully unit-tested | Phase 5 (scoped) | ✅ 16 tests passing |
| M4 | LangGraph flow: Order → Payment → Policy → Decision, producing real Explainable Output | Phase 7 (scoped) | ✅ implemented + wired into `POST /refund-requests`; 21 tests passing with mocked HTTP/LLM. **Coordinator is a deterministic pipeline, not an LLM router, in v1** — see `agent-design.md` §9 for why |
| M5 | Streamlit demo UI + Manual Review queue stub | Phase 10 (scoped) | ⏳ not started |
| M6 | CI running tests on push, README/demo polish | Phase 9 + 11 (scoped) | ⏳ not started |

## 10. Decisions Log

Resolved during stakeholder review (2026-07-02):

| Question | Decision |
|---|---|
| v1 categories | Apparel/Lifestyle + Small Electronics (non-flagship) — see §4 |
| LLM provider | Anthropic (Claude) — see §8 |
