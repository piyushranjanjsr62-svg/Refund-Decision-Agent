# Agent Design — Refund Decision Agent (v1 Draft)

Companion to [decision-matrix.md](decision-matrix.md) (what gets decided) and
[learning-roadmap.md](learning-roadmap.md) (when to build this — Phase 7, AI Orchestration).

## 1. Core Principle

The LLM orchestrates, gathers evidence, and explains. It never decides the policy outcome — that's the
deterministic Policy Engine's job (see `decision-matrix.md`). This keeps the system auditable: you can
always point to the exact rule that fired, not "the model felt like it."

This means not every named agent in the project summary needs its own LLM call. Most are deterministic
service adapters; a few genuinely need language reasoning.

## 2. Agent Roster

| Agent | Type | Responsibility | Calls | LLM? |
|---|---|---|---|---|
| **Coordinator** | Reasoning | Parses the customer's request (free text + order ref), classifies claim type (defective / wrong item / size-fit / undelivered / change-of-mind), decides which specialist agents to invoke, aggregates their outputs, hands off to Decision | Customer, Order, Payment, Logistics, Inventory, Fraud, Policy (as tools) | **Yes** |
| **Customer** | Tool | Fetch profile: account age, order/return history, loyalty tier, `trust_score` | Customer Service | No |
| **Order** | Tool | Fetch order status, items, delivery date, prior refunds already issued on this order/item | Order Service | No |
| **Payment** | Tool | Fetch captured/settled amount, payment method, chargeback flags, refund-method availability | Payment Service | No |
| **Logistics** | Tool | Fetch delivery confirmation, RTO status, arrange/track return pickup | Logistics Service | No |
| **Inventory** | Tool | Check stock availability for replacement/exchange fulfillment | Inventory Service | No |
| **Fraud** | Reasoning (light) | Run deterministic fraud scoring (image-reuse hash match, claim-frequency/pattern rules) → `fraud_score`; LLM pass only to phrase *why* a case is flagged, for audit readability | Fraud Service | Partial |
| **Policy** | Tool | Feed collected facts (`order_valid`, `payment_valid`, `category_returnable`, `within_window`, `evidence_sufficient`, `fraud_score`, `trust_score`, `high_value`) into the deterministic Policy Engine; returns the matched decision-table row | Policy Engine (internal, no external service) | **No — must stay LLM-free** |
| **Decision** | Reasoning | Synthesize the Policy Engine's outcome + all gathered evidence into the Explainable Output (Decision / Confidence / Evidence / Reasoning / Next Action) | Policy Agent's output + all evidence | **Yes** |
| **Audit** | Tool | Write the full trace (every agent call, every score, matched rule, final output, any human override) to the Audit Service | Audit Service | No |
| **Notification** | Reasoning (light) | Turn the Decision Agent's output into a customer-facing message (email/SMS/in-app) with appropriate tone | Decision Agent's output | Partial — consider merging into Decision Agent for v1 |

**4 agents need real LLM reasoning** (Coordinator, Fraud, Decision, Notification — and the last two are
"light," candidates for merging early on). **7 are deterministic tool adapters.** Don't build 11 separate
LLM-invoking nodes — it's slower, costlier, and harder to control than this split.

## 3. Orchestration Pattern

Supervisor pattern in LangGraph: **Coordinator is the supervisor**, specialist agents are tool-calling
nodes it invokes (in parallel where possible — Customer/Order/Payment/Logistics/Fraud facts don't depend
on each other and can be gathered concurrently; Policy depends on all of them being done first).

```
Customer request (free text)
        │
        ▼
   [Coordinator] ── classifies claim type, decides which tools to call
        │
   ┌────┼────────────┬───────────┬────────────┬───────────┐
   ▼    ▼             ▼           ▼            ▼           ▼
[Order][Payment] [Logistics] [Inventory] [Customer]   [Fraud]
   │    │             │           │            │           │
   └────┴─────────────┴───────────┴────────────┴───────────┘
                        │  (all facts collected)
                        ▼
                   [Policy] ── deterministic rule match (decision-matrix.md)
                        │
                        ▼
                   [Decision] ── LLM synthesizes explainable output
                        │
              ┌─────────┴─────────┐
              ▼                   ▼
          [Audit]           [Notification]
        (log everything)   (customer message)
```

If the Policy Agent's result is `Manual Review`, `Fraud Investigation`, or an exception-eligible hard
reject, the Decision Agent's output is still generated (for the human reviewer's benefit) but the actual
action is queued for a human — see `decision-matrix.md` §6 Exception process. The agent never takes the
action itself in those cases.

## 4. MVP Subset (Thin Vertical Slice)

Per `learning-roadmap.md`'s recommended build order, don't implement all 11 before proving the pattern
works. Start with **5 nodes**:

```
Coordinator → Order (tool) → Payment (tool) → Policy (tool) → Decision (LLM)
```

This is enough to run one real claim end-to-end (e.g. "item arrived damaged, within window, prepaid
order") and produce a genuine Explainable Output. Add Customer, Logistics, Inventory, Fraud, Audit, and
Notification as you expand breadth in later weeks.

## 5. Example Walkthrough (MVP subset)

1. Customer submits: "My shoes arrived with a tear, order #12345."
2. **Coordinator** classifies claim type = `damaged`, extracts order ref, calls Order and Payment tools.
3. **Order** returns: delivered 5 days ago, category = Lifestyle/Footwear (10-day window), no prior refund.
4. **Payment** returns: ₹1,200 captured via UPI, no chargeback.
5. **Coordinator** passes collected facts to **Policy**: `order_valid=true, payment_valid=true,
   category_returnable=true, within_window=true, evidence_sufficient=<pending photo>`.
6. Since no photo was provided yet, Policy Engine matches decision-table row 5 → `Request Evidence`.
7. **Decision** produces: `Decision: Request Evidence | Confidence: 95% | Evidence: [order facts] |
   Reasoning: "Claim requires photo evidence per damaged-item policy" | Next Action: prompt customer for
   photo upload`.
8. Customer uploads photo → flow re-runs with `evidence_sufficient=true` → Policy now matches row 13 →
   `Approve Refund` → Decision Agent explains it → (once Audit/Notification exist) logged and messaged.

## 7. Prompt Design Patterns (reference for AI Orchestration phase)

Not implemented yet — these are patterns to apply when the Coordinator/Decision/Notification prompts
are actually written (learning-roadmap.md Phase 7), adapted from real-world refund/return agent
prompting practice ([7 Real-World Prompts for Refund & Return Agents](https://medium.com/@Nexumo_/7-real-world-prompts-for-refund-return-agents-62b04edaf9a4)).
Its 5-stage model (classify intent → gather facts → check rules → choose outcome → communicate) maps
directly onto our existing pipeline (Coordinator classifies → tool agents gather facts → Policy Agent
checks rules → Policy Agent's matched row *is* the outcome → Decision/Notification communicate it).

- **Front-load fact-gathering.** Coordinator's claim classification should ask for all essential missing
  info (order ref, photos, description) in one pass, not iterative back-and-forth.
- **Keep `reasoning`/`next_action` in plain language, no internal jargon** ("per decision-matrix.md row
  5" belongs in `matched_rule_row`, not in the customer-facing prose) — our schema already separates
  these (`evidence` + `matched_rule_row` = audit trail, `reasoning` + `next_action` = prose), so this is
  a prompting discipline to apply, not a schema change.
- **`next_action` should read like a numbered checklist** a customer could summarize to a friend — action
  verbs, deadlines/amounts, tracking/contact info, not vague guidance.
- **Exception language must signal "one-time, not a new policy"** when communicating an approved
  exception (decision-matrix.md §6) — matches our own audit requirement that exceptions aren't
  precedent-setting.
- **Evidence requests should be collaborative, not accusatory** ("so we can resolve this faster," not
  "prove your claim") — applies to the `Request Evidence` outcome's `next_action` text.
- **Tone/de-escalation is a Notification-agent-only concern.** The Policy Engine's decision must never be
  influenced by how upset a customer sounds — only by facts. An angry customer and a calm one with
  identical facts get identical decisions; only the delivery of the message can adapt to tone. This is a
  reinforcement of the existing deterministic/language separation (agent-design.md §1), not a change to
  it.

## 8. Open Questions for Architecture Doc

- ~~Should specialist tool-agents run in parallel (LangGraph fan-out) or sequentially?~~ **Resolved in
  v1 (§9): parallel**, via LangGraph fan-out from `START`. Surfaced a real gotcha — see §9.
- Does Fraud always run, or only for claim types with elevated fraud risk (e.g. skip deep fraud checks
  for a ₹50 grocery refund)? Still open — Fraud isn't in v1's scope yet (prd.md §7).
- Where does conversation state live between turns (e.g. customer comes back later with the photo) —
  LangGraph checkpointing vs. a DB-backed session table? Still open — see §9's note on the evidence
  endpoint.

## 9. v1 Implementation (AI Orchestration)

Implemented in `agents/`. One real scope reduction from this doc's original vision, found while
building it, plus one concrete LangGraph gotcha worth knowing about.

**Scope reduction: the Coordinator is a deterministic pipeline in v1, not an LLM router.** §2 above
describes the Coordinator as an LLM that parses free text and *dynamically decides* which specialists to
call. But `api-spec.md`'s `RefundRequestIn` already requires a structured `claim_type` field (not just
free text), and v1's specialist sequence is fixed — Order and Payment always both run, no branching.
Building a dynamic LLM-driven router for a fixed 2-call sequence would be solving a problem v1 doesn't
have. So `agents/graph.py` is a **fixed LangGraph pipeline**: `fetch_order_item` and `fetch_payment` fan
out from `START` (they don't depend on each other), fan in at `run_policy`, then `make_decision`. The
dynamic routing this doc originally described becomes genuinely necessary in v2, once Fraud/Logistics/
Inventory give the Coordinator real branches to choose between.

**Only `make_decision` (agents/decision_node.py) calls the LLM.** `fetch_order_item`/`fetch_payment`
(agents/nodes.py) are plain HTTP calls; `run_policy` wraps `policy_engine.evaluate()` — both fully
deterministic, per §1. The Decision node's output schema (`DecisionNarrative`) has no `outcome` or
`confidence` field at all — the LLM is structurally unable to change what was already decided, not just
instructed not to. Confidence itself is computed by the Policy Engine (decision-matrix.md §7's
heuristic), never by the LLM — see decision-matrix.md §10.

**LLM failures fall back to Manual Review, not a crash** (architecture.md §6): one retry, then a
fallback decision built from the raw facts with a note that automated explanation failed.

**LangGraph gotcha found while implementing:** `fetch_order_item` and `fetch_payment` run in the same
"superstep" (both start from `START`) — LangGraph runs them against the *same* pre-step state snapshot,
so neither can see the other's result mid-step. If both write to the same state key (`error`, when both
services happen to fail at once) without an explicit merge strategy, LangGraph raises
`InvalidUpdateError` rather than guessing which write should win. Fixed with `Annotated[str, reducer]`
on the `error` key (`agents/state.py`) — every other state key is written by exactly one node, so this
is the only one that needed it.

**Evidence resubmission (`POST /refund-requests/{id}/evidence`) wired up 2026-07-13.** Re-invokes the
same graph from the *stored* decision's `order_id`/`order_item_id`/`claim_type`/`claim_text` (not the
request body) with `evidence_provided=True`, then updates that same `Decision` row in place — this is
the same claim's second act, not a new claim. Only valid while the decision's outcome is still
`request_evidence` (409 otherwise); that state check is what replaces `POST /refund-requests`'s
claim-hash idempotency check here, since this is a different route that never touches it. This is also
where the "conversation state between turns" open question above ends up resolved: the state lives in
the `decisions` row itself, not in a separate session/checkpoint store.

**Tested without any live infrastructure:** HTTP calls mocked via a fake `httpx.get`, the LLM mocked via
dependency injection (`make_decision(state, llm=fake_llm)`), including a full graph run
(`agents/graph.refund_decision_graph.invoke(...)`) with both mocked — proves the fan-out/fan-in wiring
and full state handoff work end-to-end without needing Postgres or a real Anthropic API key.
