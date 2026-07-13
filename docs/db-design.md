# Database Design — Refund Decision Agent (v1)

Companion to [architecture.md](architecture.md) §1-2 (which tables exist, per which service) and
[decision-matrix.md](decision-matrix.md) (why the schema is shaped this way). This doc documents the
actual schema, implemented as SQLAlchemy models under `services/*/app/models.py` and versioned via
Alembic (`alembic/versions/0001_initial_schema.py`).

## 1. Entity-Relationship Diagram

```
┌─────────────────────┐        ┌──────────────────────┐
│ orders               │        │ order_items          │
│ (Order Service)      │ 1    N │ (Order Service)       │
│ id (PK)              │───────▶│ id (PK)               │
│ order_number         │        │ order_id (FK→orders)  │
│ customer_name        │        │ category              │
│ customer_email       │        │ item_name             │
│ status                │        │ item_price            │
│ delivered_at          │        │ quantity              │
│ created_at            │        └──────────┬────────────┘
└───────────────────────┘                    │
                                              │ referenced by UUID only, no FK
        ┌─────────────────────┐              │ (different service's table)
        │ payments             │              │
        │ (Payment Service)    │              │
        │ id (PK)               │              │
        │ order_id (no FK) ─────┼──────────────┘
        │ amount_captured       │
        │ method                │
        │ status                │
        │ refund_method_available│
        │ captured_at            │
        └─────────────────────────┘

        ┌───────────────────────────┐
        │ decisions                  │
        │ (Refund API)                │
        │ id (PK)                     │
        │ order_id (no FK) ───────────┼──── references order_items' parent, no FK
        │ order_item_id (no FK) ──────┼──── references order_items.id, no FK
        │ claim_type                  │
        │ claim_text                  │
        │ claim_hash                  │
        │ outcome                     │
        │ confidence                  │
        │ evidence (JSONB)            │
        │ reasoning                   │
        │ next_action                 │
        │ matched_rule_row            │
        │ status                      │
        │ created_at                  │
        │ UNIQUE(order_item_id, claim_hash)
        └───────────────────────────┘
```

## 2. Design Decisions

**Header/detail split (`orders` / `order_items`).** Decisions are scoped per line item
(`decision-matrix.md` §1), so `order_item_id` — not `order_id` — is what a `Decision` row attaches to.
v1 test data only ever creates one `OrderItem` per `Order` (`prd.md` §4), but the schema supports
multiple from day one, so that's a data-seeding choice, not a schema limitation to redo later.

**No cross-service foreign keys.** `payments.order_id`, `decisions.order_id`, and
`decisions.order_item_id` are plain UUID columns, not `ForeignKey`s — see the docstrings in
`payment_service/app/models.py` and `refund_api/app/models.py`. Real FKs only exist between
`orders` and `order_items`, because those two tables are owned by the *same* service. This mirrors
what would be true if these were genuinely separate databases, even though `architecture.md` D2 has
them sharing one physical Postgres instance for v1 convenience.

**String enums, not free-text.** `status`, `category`, `claim_type`, `outcome`, etc. are all
Postgres `ENUM` types via SQLAlchemy's `Enum`, not plain strings. This means an invalid value (e.g. a
typo'd category) is rejected at the database level, not just in application code — a second line of
defense consistent with the project's general "policy/data correctness shouldn't rely on the LLM
getting it right" philosophy.

**`evidence` is JSONB, not fixed columns.** The facts backing a decision (order age, fraud score,
checklist results, etc.) vary by outcome and will grow as v2 adds more agents/signals. Modeling it as a
flexible JSONB blob avoids a schema migration every time a new fact type is added, while still being
queryable (Postgres can index/query into JSONB) — a deliberate exception to "always use typed columns,"
made because the alternative (a new nullable column per fact, forever) is worse here.

**Idempotency via `UNIQUE(order_item_id, claim_hash)`.** Resolves the open question from
`architecture.md` §10. `claim_hash` is computed as `sha256(claim_text.strip().lower())`, truncated to
16 hex characters — simple, deterministic, and human-inspectable in a debugger. Two submissions of the
same claim text against the same line item collide on this constraint; the API layer (built in a later
phase) catches that and returns the existing `Decision` row instead of re-running the agent graph. This
is intentionally text-based rather than claim-type-based, so a customer re-describing the *same* issue
differently is treated as a new claim, not silently merged.

## 3. What Got Built This Phase

- `common/db.py` — shared SQLAlchemy `Base`, engine, session factory (connection scaffolding only, no
  models — see its docstring).
- `services/order_service/app/models.py` — `Order`, `OrderItem`.
- `services/payment_service/app/models.py` — `Payment`.
- `services/refund_api/app/models.py` — `Decision`. **Updated 2026-07-03:** `DecisionOutcome` gained a
  `REPLACEMENT` value via migration `0002_add_replacement_outcome.py` — it turned out to be reachable in
  v1 after all (`decision-matrix.md` §10, `prd.md` §4 correction), not a v2-only outcome as originally
  scoped.
- `alembic/` — initialized, `env.py` wired to import all three services' models so
  `Base.metadata` is complete, and to read `DATABASE_URL` from `.env` instead of a committed config
  value.
- `alembic/versions/0001_initial_schema.py` — hand-written initial migration (no live DB existed yet to
  autogenerate against — see the migration's own docstring). Verified with `alembic history`, which
  doesn't require a DB connection; **not yet run** against a real database (`alembic upgrade head`) —
  that happens once Postgres is stood up in the Mock Services phase.
- `requirements.txt` — `SQLAlchemy`, `alembic`, `psycopg2-binary`, `python-dotenv` (this phase's deps
  only; more get added per `learning-roadmap.md` as later phases need them).
- `.env.example` — documents the required environment variables without committing real secrets.
- `pyproject.toml` — makes the repo an installable package (`pip install -e .`), so `common` and
  `services.*` import cleanly from anywhere (Alembic, and later FastAPI apps + Pytest) without
  per-file `sys.path` hacks. Added after a structure review; `alembic/env.py`'s original manual
  `sys.path.insert(...)` was removed once this made it redundant.

## 4. How to Actually Run This (once Postgres exists)

Not runnable yet — needs the Mock Services phase to stand up Postgres via Docker Compose first. Once it
does:
```bash
# from the repo root, with .venv activated and .env populated
alembic upgrade head
```
This creates all 4 tables + enum types in one shot, using migration `0001`.

## 5. Open Questions for API Design Stage

- Seed/fixture data plan — how many synthetic orders/payments per category for local dev and for the
  Pytest suite?
- Should `claim_hash` collisions (customer re-submits identical text) return HTTP 200 with the existing
  decision, or a distinct status code signaling "this was already processed"?
