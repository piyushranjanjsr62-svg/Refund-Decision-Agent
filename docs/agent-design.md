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

## 6. Open Questions for Architecture Doc

- Should specialist tool-agents run in parallel (LangGraph fan-out) or sequentially? Parallel is faster
  but needs the Coordinator to handle partial failures (e.g. Logistics service down).
- Does Fraud always run, or only for claim types with elevated fraud risk (e.g. skip deep fraud checks
  for a ₹50 grocery refund)? Affects latency/cost tradeoff.
- Where does conversation state live between turns (e.g. customer comes back later with the photo) —
  LangGraph checkpointing vs. a DB-backed session table?
