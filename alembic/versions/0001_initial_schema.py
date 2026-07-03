"""initial schema: orders, order_items, payments, decisions

Written by hand rather than via `alembic revision --autogenerate` because no live
Postgres instance exists yet (that lands in the Mock Services phase). Every migration
after this one should use --autogenerate against the running dev DB as normal — this
is a one-time exception, not the pattern going forward.

Revision ID: 0001
Revises:
Create Date: 2026-07-03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_number", sa.String(), nullable=False),
        sa.Column("customer_name", sa.String(), nullable=False),
        sa.Column("customer_email", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("placed", "delivered", "cancelled", name="order_status"),
            nullable=False,
        ),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_orders_order_number", "orders", ["order_number"], unique=True)

    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id"),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.Enum("apparel_lifestyle", "small_electronics", name="category"),
            nullable=False,
        ),
        sa.Column("item_name", sa.String(), nullable=False),
        sa.Column("item_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])

    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        # No ForeignKey here — Payment Service doesn't own `orders` (see models.py docstring).
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount_captured", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "method",
            sa.Enum("upi", "card", "netbanking", "cod", "wallet", name="payment_method"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("captured", "refunded", "partially_refunded", name="payment_status"),
            nullable=False,
        ),
        sa.Column("refund_method_available", sa.Boolean(), nullable=False),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"])

    op.create_table(
        "decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        # No ForeignKeys on order_id / order_item_id — Refund API doesn't own those tables either.
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "claim_type",
            sa.Enum("damaged", "wrong_item", "size_fit", "change_of_mind", name="claim_type"),
            nullable=False,
        ),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("claim_hash", sa.String(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(
                "approve_refund",
                "reject_refund",
                "exchange",
                "request_evidence",
                "manual_review",
                name="decision_outcome",
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("matched_rule_row", sa.String(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("resolved", "pending_review", name="decision_status"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_decisions_order_id", "decisions", ["order_id"])
    op.create_index("ix_decisions_order_item_id", "decisions", ["order_item_id"])
    op.create_unique_constraint(
        "uq_decision_idempotency", "decisions", ["order_item_id", "claim_hash"]
    )


def downgrade() -> None:
    op.drop_table("decisions")
    op.drop_table("payments")
    op.drop_table("order_items")
    op.drop_table("orders")
    # Enum types created inline above are dropped automatically by Postgres when the
    # last table referencing them is dropped, EXCEPT they need an explicit drop with
    # SQLAlchemy's own Enum type since it tracks them separately — belt and suspenders:
    sa.Enum(name="decision_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="decision_outcome").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="claim_type").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="payment_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="payment_method").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="category").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="order_status").drop(op.get_bind(), checkfirst=True)
