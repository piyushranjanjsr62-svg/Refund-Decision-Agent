"""add 'replacement' to decision_outcome enum

Fixes a gap found while building the Policy Engine (decision-matrix.md §10, prd.md §4
correction, 2026-07-03): Small Electronics is configured replacement-only, so Replacement
is reachable in v1, not deferred to v2 as originally scoped.

Postgres won't let ALTER TYPE ... ADD VALUE run inside the same transaction that might use
the new value, and Alembic wraps migrations in a transaction by default — this is a real
gotcha, not boilerplate. `autocommit_block()` runs this one statement outside that transaction.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-03
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE decision_outcome ADD VALUE IF NOT EXISTS 'replacement'")


def downgrade() -> None:
    # Postgres has no ALTER TYPE ... DROP VALUE — removing an enum value requires rebuilding
    # the type (create new type, migrate column, drop old type). Not worth the complexity for
    # a value that's a legitimate part of the domain (not a mistake to revert) — no-op.
    pass
