# Decision Matrix — Refund Decision Agent (v1 Draft)

Source inputs: [Refund_Decision_Agent_Project_Summary.md](../Refund_Decision_Agent_Project_Summary.md) and
`flipkart-refund.pdf` (Flipkart's public Return Policy — used as a real-world reference for category
return windows and evidence rules, not copied verbatim). This is a first draft to unblock the PRD; refine
after stakeholder review.

## 1. Purpose

Define, per Policy Area, the checks the agent runs and how check outcomes combine into one of the
8 Decision Outcomes. This is the contract between the Policy Engine, the Decision Agent, and the
explainable output.

**Scope:** this matrix is evaluated **per order line item**, not per order. A single refund request
against a multi-item order produces one independent decision (with its own evidence/reasoning/audit
trail) per line item — e.g. a defective item in an order can be approved while a change-of-mind item
in the same order is rejected.

## 2. Policy Area Checks

| Policy Area | What it checks | Data source | Pass / Fail signal |
|---|---|---|---|
| Order Validation | Order exists, item in order, order status (delivered/undelivered/cancelled), no duplicate refund already issued | Order Service | `order_valid: bool` |
| Payment Validation | Payment captured & settled, refund method available (original method / bank / wallet), no open chargeback | Payment Service | `payment_valid: bool` |
| Product Eligibility | Category is returnable at all; if not, only defect/wrong-item/undelivered claims are in scope | Policy config (category table, §3) | `category_returnable: bool`, `claim_type` |
| Return Window | Days since delivery (or installation, where applicable) vs. category window | Order Service (delivered_at) + Policy config | `within_window: bool` |
| Evidence Validation | For damage / wrong-item / missing-accessory claims: photo/video provided and consistent with claim; for pickup-based returns: product condition checklist (§4) | Customer input + Logistics pickup QC | `evidence_sufficient: bool` |
| Customer Trust | Return rate, refund-to-order ratio, account age, prior fraud flags, loyalty tier | Customer Service | `trust_score: 0-100` |
| Fraud Assessment | Image reuse detection, claim pattern anomalies (repeat "item not received"), address/device risk signals | Fraud Service | `fraud_score: 0-100` |
| High Value Orders | Line-item price vs. category-relative threshold (top 10% of price distribution for that category, not a flat ₹ figure) | Order Service + Policy config (per-category price percentile, refreshed periodically) | `high_value: bool` |

## 3. Return Window & Action Config (category-driven, not hardcoded)

Modeled on the real-world table in `flipkart-refund.pdf`. Store as data (DB table / policy config file),
not code, so it can change without redeploying the agent.

| Category example | Window | Allowed actions | Notes |
|---|---|---|---|
| Fresh produce, dairy | 1–2 days | Refund only | Perishable — fast decay of eligibility |
| Grocery (packaged) | 3–7 days | Refund only | |
| Apparel / lifestyle | 10 days | Refund, Replacement, Exchange | Size/fit exchanges common |
| Books, toys, sporting goods | 7 days | Refund or Replacement | Must be unused, original packaging |
| Small electronics (non-flagship brands) | 7 days | Replacement only | Defect-gated, one replacement max |
| Flagship electronics / mobiles (brand-authorized service) | 7 days | Service-center repair/replacement only | Agent should route to Manual Review — outside its own authority |
| Furniture, large appliances | 10 days | Refund or Replacement | Requires authorized-personnel installation to qualify |
| Medicines | 2–3 days | Refund only | Damaged/wrong/expired only |
| Innerwear, personal care, diapers, etc. | Non-returnable | None (except undelivered / wrong item / damaged-on-arrival) | Hygiene exclusion — hard rule, see §6 |
| "No Questions Asked" categories | Config-defined | Refund or Replacement (one-time) | Still subject to fraud check |

Config schema sketch:
```
category_id, return_window_days, allowed_actions[], requires_authorized_service (bool),
max_replacements (int), hygiene_excluded (bool)
```

High-value threshold is tracked separately, per category, since a category-relative definition needs
its own refresh cadence independent of return-window rules:
```
category_id, p90_price (₹, recomputed on a schedule e.g. weekly), high_value_percentile (default: 90)
```
A line item is `high_value` when its price ≥ `p90_price` for its category. This avoids flagging a
₹9,000 item as "high value" in electronics (where p90 might be ₹40,000) while correctly flagging it
in an accessories category (where p90 might be ₹2,000).

## 4. Evidence / Pickup QC Checklist

Applies when a refund/replacement requires the physical product back (vs. "no return needed" refunds
like undelivered orders):

- **Correct product** — IMEI/serial/brand matches order, MRP tag attached
- **Complete product** — all in-box accessories, freebies, combos present
- **Unused product** — unwashed/unsoiled, seals intact, device factory-reset & screen-lock removed
- **Undamaged product** — no cracks/dents/tears
- **Undamaged packaging** — original box intact

Any failed checklist item → `evidence_sufficient: false` → routes toward Reject or Manual Review
depending on claim type (see §5, rows 3 and 9).

## 5. Decision Table

Evaluated top-down; first matching row wins. `–` means "don't care."

| # | order_valid | payment_valid | category_returnable | within_window | evidence_sufficient | fraud_score | trust_score | high_value | → Decision | Next Action |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | false | – | – | – | – | – | – | – | **Reject Refund** | Notify customer: invalid/duplicate order reference |
| 1b | true | false | – | – | – | – | – | – | **Manual Review** | Order is valid but payment isn't — a system data inconsistency, not a customer-caused rejection; needs human verification. **Gap found and fixed 2026-07-03** while implementing the Policy Engine: the original table had no row for this combination — rows 2-13 all implicitly assumed `payment_valid=true`, leaving this case undefined |
| 2 | true | – | – | – | – | – | – | – (claim = "undelivered", confirmed by Logistics) | **Approve Refund** | Full refund, no evidence required |
| 3 | true | true | false (hygiene-excluded, no defect claim) | – | – | – | – | – | **Reject Refund** | Explain non-returnable category |
| 4 | true | true | true | false | – | – | – | – | **Reject Refund** | Explain window expired. AI may *flag* the case as exception-eligible (e.g. high trust_score) but cannot grant it — see §6 exception process |
| 5 | true | true | true | true | false | – | – | – | **Request Evidence** | Ask customer for photo/video or wait for pickup QC |
| 6 | true | true | true | true | true | ≥70 | – | – | **Fraud Investigation** | Escalate to Fraud team, freeze auto-decision |
| 7 | true | true | true | true | true | 40–69 | – | – | **Manual Review** | Human reviews evidence + fraud signals |
| 8 | true | true | true | true | true | <40 | – | true (line-item price ≥ category p90) | **Manual Review** | High-value line items always get human sign-off |
| 9 | true | true | true | true | true | <40 | <30 | false | **Manual Review** | Low trust customer, even with clean claim |
| 10 | true | true | true | true | true | <40 | ≥30 | false, category = defect-gated brand electronics | **Replacement** | Route to brand service center per §3 |
| 11 | true | true | true | true | true | <40 | ≥30 | false, category = apparel, claim = size/fit | **Exchange** | Arrange pickup + reship new size |
| 12 | true | true | true | true | true | <40 | ≥30 | false, refund method unavailable (e.g. COD, no bank on file) | **Store Credit** | Issue eGV at refund value **+5–10% bonus** (config: `store_credit_bonus_pct`), notify customer of reason and bonus |
| 13 | true | true | true | true | true | <40 | ≥30 | false | **Approve Refund** | Process refund via original payment method |

**Store credit bonus:** applied only when Store Credit is the *system-selected* outcome (row 12 — refund
method unavailable), not when a customer proactively chooses store credit over an available cash refund.
Bonus percentage is a tunable config value (start at 5%), and must appear in the Evidence section of the
explainable output so the customer sees why the amount is higher than the paid price.

## 6. Hard Rules (AI cannot override — from summary's "AI Responsibilities" constraint)

1. Return window expiry is a hard reject — no AI-level exception.
2. Hygiene/no-return categories are never auto-approved for change-of-mind; only undelivered / wrong-item /
   damaged-on-arrival claims can proceed, and only after evidence.
3. No duplicate refunds — if Order Service shows a refund already issued for this order/item, decision is
   always `Reject Refund` regardless of other signals (row 1 covers this via `order_valid`).
4. Refund amount can never exceed the captured payment amount for that order/item.
5. `fraud_score ≥ 70` always routes to Fraud Investigation, overriding every other branch — this row must
   be evaluated first in implementation even though it's listed as row 6 here for readability.

### Exception process

Every hard rule above can only be overridden by a **human agent**, never by the AI directly. Concretely:

- The AI's output for a hard-reject case (e.g. row 4, window expired) may include an `exception_eligible: true`
  flag plus reasoning (e.g. "trust_score 92, first return in 18 months") — this is a *suggestion surfaced to
  a human*, not a decision.
- A human agent with exception-granting permission reviews the flagged case and either upholds the reject or
  grants the exception (e.g. approves a late return as store credit).
- Every exception grant is written to the **Audit service** with: original AI decision, human agent ID,
  timestamp, reason for override, and the resulting action. This is non-negotiable for compliance —
  no exception path exists that bypasses the audit log.
- The AI never re-attempts to grant the same exception automatically in future cases, even for the same
  customer — each exception is a one-off human judgment call, not a new policy.

## 7. Explainable Output Template

Every decision the agent returns must populate:

```
Decision: <one of the 8 outcomes>
Confidence: <0-100%, derived from how many rule branches were ambiguous/borderline>
Evidence: <bulleted list of the facts used: order status, days since delivery, checklist results, scores>
Reasoning: <1-3 sentences, plain language, referencing the matched decision-table row>
Next Action: <system action + customer-facing message>
```

Confidence heuristic (v1): start at 100%, subtract 15 for each borderline signal (e.g. window expired by
≤1 day, fraud_score within 5 points of a threshold, trust_score within 5 points of a threshold). Below 60%
confidence always forces `Manual Review` regardless of which row matched.

## 8. Decisions Log

Resolved during stakeholder review (2026-07-02):

| Question | Decision |
|---|---|
| High-value threshold | Category-relative: top 10% (p90) of price within that category, not a flat ₹ figure — see §2 and §3 |
| Store credit incentive | Yes, +5–10% bonus (`store_credit_bonus_pct`, default 5%), only when store credit is system-selected (row 12), not customer-chosen |
| Exception authority | Human agent only, every grant logged to Audit service with reason and reviewer ID — see §6 Exception process |
| Multi-item order scope | Decision is per line item, not per order — see §1 Scope |

## 9. Remaining Open Questions for PRD Stage

- What's the actual review SLA for Manual Review / Fraud Investigation queues (affects customer-facing
  timelines and staffing)?
- Does `store_credit_bonus_pct` vary by category or customer tier, or is one flat default enough for v1?
- How is the category p90 price recomputed — batch job cadence, and what happens to in-flight decisions
  if the threshold shifts mid-review?
- Who holds "exception-granting permission" — all CS agents, or a specific tier/role?

## 10. v1 Implementation Mapping (Policy Engine)

Implemented in `policy_engine/`. Only the subset of this table reachable given v1's scope (`prd.md` §4:
2 categories, no Fraud/Customer agents yet) is coded — rows requiring `fraud_score`/`trust_score` (6, 7,
9) and Store Credit (row 12, needs `refund_method_available` reasoning tied to Payment) are **not**
implemented yet; they're added back once the Fraud/Customer agents land in v2, per `prd.md` §7.

**Rows implemented in v1, in evaluation order:**
1. Row 1 — `order_valid=false` → Reject Refund
2. Row 1b — `payment_valid=false` → Manual Review (gap fix, see §5)
3. Row 4 — `within_window=false` → Reject Refund
4. Row 5 — `evidence_sufficient=false` → Request Evidence
5. Row 8 (v1 variant) — `high_value=true` → Manual Review, using a **flat per-category ₹ threshold**
   (`policy_engine/config.py`), not the p90-percentile design from §2/§3 — that needs real price
   distribution data this project doesn't have yet (`prd.md` §7 explicit v1 deferral)
6. **Terminal outcome, derived from category config's `allowed_actions` + `claim_type`** (replaces rows
   10/11/13's separate conditions with one config-driven lookup): `claim_type=size_fit` and `"exchange"`
   allowed → Exchange; else `"refund"` allowed → Approve Refund; else `"replacement"` allowed →
   Replacement; else → Manual Review (safety net, shouldn't trigger with v1's 2 categories)

**Correction to `prd.md` §4 (2026-07-03):** Small Electronics is configured `allowed_actions=
["replacement"]` only (§3) — meaning **Replacement is reachable in v1**, not deferred to v2 as
originally scoped. Any clean damaged-electronics claim resolves to Replacement, never Approve Refund,
by construction of the category config. `prd.md` and `db-design.md`'s `DecisionOutcome` enum are
updated to match (new Alembic migration `0002_add_replacement_outcome.py`).

**v1 placeholder thresholds** (`policy_engine/config.py`, tune later): Apparel/Lifestyle high-value ≥
₹4,000; Small Electronics high-value ≥ ₹15,000.
