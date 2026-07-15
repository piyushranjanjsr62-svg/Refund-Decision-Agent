# API Design — Refund Decision Agent (v1)

Companion to [architecture.md](architecture.md) (which services exist) and
[db-design.md](db-design.md) (the tables backing these endpoints). Implemented as
`services/*/app/schemas.py` (Pydantic request/response models) and `services/*/app/main.py`
(FastAPI apps) — running `uvicorn` on any of them serves interactive docs at `/docs`.

## 1. Conventions

- **No path versioning** (no `/v1/...` prefix) — a single-version learning project doesn't need it yet;
  add a prefix later only if a real second version is ever needed (avoid designing for a hypothetical).
- **Error format:** every non-2xx response body is `{"error_code": "SOME_CODE", "message": "human-readable"}`,
  raised via FastAPI's `HTTPException(status_code=..., detail={"error_code": ..., "message": ...})`.
- **IDs:** all resource IDs are UUIDs (matching `db-design.md`), serialized as strings in JSON.
- **501 vs 404 vs 400:** `404` = resource doesn't exist; `400`/`422` = malformed/invalid request
  (422 is FastAPI's automatic Pydantic-validation-failure status); `501` = endpoint exists in the
  contract but its logic depends on a project phase not yet built (used only in Refund API for now).

## 2. Order Service (`services/order_service/app/main.py`)

Owns `orders` and `order_items` (db-design.md §3). Fully implemented — no live Postgres to run it
against yet (Mock Services phase), but the logic itself is real, not stubbed.

| Method | Path | Purpose | Request | Response | Status |
|---|---|---|---|---|---|
| GET | `/health` | Liveness check | — | `{"status": "ok"}` | 200 |
| POST | `/orders` | Create an order + its line items (seeding/testing) | `OrderCreateIn` | `OrderOut` | 201 |
| GET | `/orders/{order_id}` | Fetch an order with all its items | — | `OrderOut` | 200 / 404 |
| GET | `/orders/{order_id}/items/{item_id}` | Fetch one line item, flattened with its parent order's status/delivery info — this is what the Coordinator's Order tool-call actually uses | — | `OrderItemDetailOut` | 200 / 404 |

`OrderItemDetailOut` exists as its own schema (not just "the item") because the Policy Engine needs
`delivered_at` and `order_status` (order-level facts) alongside `category`/`price` (item-level facts) in
one shot — this saves the Coordinator from making two calls for a single line-item decision.

## 3. Payment Service (`services/payment_service/app/main.py`)

Owns `payments`. Fully implemented, same caveat as above.

| Method | Path | Purpose | Request | Response | Status |
|---|---|---|---|---|---|
| GET | `/health` | Liveness check | — | `{"status": "ok"}` | 200 |
| POST | `/payments` | Create a payment record (seeding/testing) | `PaymentCreateIn` | `PaymentOut` | 201 |
| GET | `/payments/by-order/{order_id}` | Fetch the payment for an order (v1: one payment per order) | — | `PaymentOut` | 200 / 404 |

## 4. Refund API (`services/refund_api/app/main.py`)

Owns `decisions`; also hosts the LangGraph agent runtime (architecture.md D1). The queue/review
endpoints are fully implemented now (plain DB queries); the two that require the Policy Engine and
agents return `501` until those phases land.

| Method | Path | Purpose | Request | Response | Status |
|---|---|---|---|---|---|
| GET | `/health` | Liveness check | — | `{"status": "ok"}` | 200 |
| POST | `/refund-requests` | Submit a claim; runs the full agent graph and returns a decision | `RefundRequestIn` | `DecisionOut` | 200 / **501** (Policy Engine + Agents not built yet) |
| GET | `/refund-requests/{decision_id}` | Fetch a decision by ID | — | `DecisionOut` | 200 / 404 |
| GET | `/refund-requests?status=pending_review` | List the Manual Review queue (FR-8) | — | `list[DecisionOut]` | 200 |
| POST | `/refund-requests/{decision_id}/review` | Human resolves a `pending_review` decision | `ReviewIn` | `DecisionOut` | 200 / 404 / 409 (already resolved) |
| POST | `/refund-requests/{decision_id}/evidence` | Attach evidence to a `request_evidence` decision, re-triggering the agent | `EvidenceSubmissionIn` | `DecisionOut` | 200 / 404 (no such decision) / 409 (outcome isn't `request_evidence`) |

## 5. Idempotency — resolves `db-design.md` §5 open question

A duplicate `POST /refund-requests` (same `order_item_id` + same `claim_text`) hits the
`UNIQUE(order_item_id, claim_hash)` constraint from `db-design.md`. Decision: **return HTTP 200 with
the existing `Decision`**, with `already_processed: true` added to the response body — not a distinct
status code. Reasoning: from the caller's perspective (Streamlit, or a future real client) this isn't
an error, it's the expected idempotent behavior — treating it as a 4xx would make the client handle a
"success" as if it were a failure.

## 6. Schemas (Pydantic — request/response contracts)

```python
# order_service — OrderItemDetailOut (the shape the Coordinator actually consumes)
{
  "order_id": "uuid",
  "item_id": "uuid",
  "category": "apparel_lifestyle" | "small_electronics",
  "item_name": "str",
  "item_price": "decimal",
  "quantity": "int",
  "order_status": "placed" | "delivered" | "cancelled",
  "delivered_at": "datetime | null"
}

# refund_api — DecisionOut (the Explainable Output, decision-matrix.md §7, as JSON)
{
  "id": "uuid",
  "order_id": "uuid",
  "order_item_id": "uuid",
  "claim_type": "damaged" | "wrong_item" | "size_fit" | "change_of_mind",
  "outcome": "approve_refund" | "reject_refund" | "exchange" | "replacement" | "request_evidence" | "manual_review",
  "confidence": "int (0-100, computed by the Policy Engine — see decision-matrix.md §7, never by the LLM)",
  "evidence": { "...": "flexible JSON, see db-design.md §2" },
  "reasoning": "str",
  "next_action": "str",
  "matched_rule_row": "str | null",
  "status": "resolved" | "pending_review",
  "created_at": "datetime",
  "already_processed": "bool"
}

# refund_api — RefundRequestIn (updated 2026-07-03: added evidence_provided)
{
  "order_id": "uuid",
  "order_item_id": "uuid",
  "claim_text": "str",
  "claim_type": "damaged" | "wrong_item" | "size_fit" | "change_of_mind",
  "evidence_provided": "bool, default false — true if evidence was attached with this submission"
}
```

## 7. What Got Built This Phase

- `services/order_service/app/schemas.py`, `main.py` — fully implemented.
- `services/payment_service/app/schemas.py`, `main.py` — fully implemented.
- `services/refund_api/app/schemas.py`, `main.py` — fully implemented, including
  `POST /refund-requests/{id}/evidence` (2026-07-13): re-invokes the agent graph from the decision's
  *stored* facts with `evidence_provided=True`, and updates that same row in place rather than creating
  a new decision — only valid while the decision's outcome is still `request_evidence` (409 otherwise).
- `fastapi`, `uvicorn[standard]` added to `requirements.txt`.

Verified via `TestClient` against each app's `/health` and `/openapi.json` (no DB connection required
for either) — confirms routes, schemas, and the app itself are wired correctly before Postgres exists.

## 8. Open Questions for Policy Engine / Mock Services Stage

- Exact error code list (`ORDER_NOT_FOUND`, `ITEM_NOT_FOUND`, etc.) — defined ad hoc in code for now,
  worth centralizing into one module once more services/errors exist.
- Pagination for `GET /refund-requests?status=pending_review` — not needed at v1's data volume, revisit
  if the review queue ever grows large in a demo.
