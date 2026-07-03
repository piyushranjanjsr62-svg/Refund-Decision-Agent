"""
Refund API owns this table — it's the record of every decision the agent has made,
which is what makes the system auditable/explainable (prd.md §6 NFRs). Like payments.py,
order_id and order_item_id here have NO foreign keys — Refund API doesn't own the orders
tables, it only learns about them via the Order Service's HTTP API.

The (order_item_id, claim_hash) unique constraint is what implements idempotency
(architecture.md §8): resubmitting the same claim on the same line item returns the
existing decision instead of creating a duplicate / re-running the whole agent graph.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID

from common.db import Base


class ClaimType(str, enum.Enum):
    DAMAGED = "damaged"
    WRONG_ITEM = "wrong_item"
    SIZE_FIT = "size_fit"
    CHANGE_OF_MIND = "change_of_mind"


class DecisionOutcome(str, enum.Enum):
    """Only the 5 outcomes reachable in v1's decision-table subset (prd.md §4) are listed
    here. The other 3 (Replacement, Store Credit, Fraud Investigation) are added to this
    enum — via a migration — once the v2 agents that can actually produce them exist."""
    APPROVE_REFUND = "approve_refund"
    REJECT_REFUND = "reject_refund"
    EXCHANGE = "exchange"
    REQUEST_EVIDENCE = "request_evidence"
    MANUAL_REVIEW = "manual_review"


class DecisionStatus(str, enum.Enum):
    RESOLVED = "resolved"
    PENDING_REVIEW = "pending_review"


class Decision(Base):
    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("order_item_id", "claim_hash", name="uq_decision_idempotency"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), nullable=False, index=True)       # no FK — see module docstring
    order_item_id = Column(UUID(as_uuid=True), nullable=False, index=True)  # no FK — see module docstring

    claim_type = Column(Enum(ClaimType, name="claim_type"), nullable=False)
    claim_text = Column(Text, nullable=False)
    claim_hash = Column(String, nullable=False)  # see docs/db-design.md for how this is computed

    # The Explainable Output (decision-matrix.md §7), one column per field:
    outcome = Column(Enum(DecisionOutcome, name="decision_outcome"), nullable=False)
    confidence = Column(Integer, nullable=False)  # 0-100
    evidence = Column(JSONB, nullable=False)       # structured facts used (order/payment data, scores)
    reasoning = Column(Text, nullable=False)
    next_action = Column(Text, nullable=False)
    matched_rule_row = Column(String, nullable=True)  # e.g. "decision-matrix.md row 13" — traceability

    status = Column(Enum(DecisionStatus, name="decision_status"), nullable=False, default=DecisionStatus.RESOLVED)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
