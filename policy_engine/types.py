"""
Pure-Python input/output types for the Policy Engine. Deliberately zero dependency on
FastAPI, Pydantic, or SQLAlchemy — this package must never accidentally become an
HTTP-callable service (architecture.md D4: the Policy Agent is always an in-process call,
never a network hop the LLM could route around).

This means these enums *duplicate* the values in services/order_service/app/models.py and
services/refund_api/app/models.py rather than importing them — a deliberate small
duplication in exchange for full decoupling from the persistence layer. If you add a
category or claim type, update both here and in the relevant SQLAlchemy model + migration.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum


class Category(str, Enum):
    APPAREL_LIFESTYLE = "apparel_lifestyle"
    SMALL_ELECTRONICS = "small_electronics"


class ClaimType(str, Enum):
    DAMAGED = "damaged"
    WRONG_ITEM = "wrong_item"
    SIZE_FIT = "size_fit"
    CHANGE_OF_MIND = "change_of_mind"


class DecisionOutcome(str, Enum):
    APPROVE_REFUND = "approve_refund"
    REJECT_REFUND = "reject_refund"
    EXCHANGE = "exchange"
    REPLACEMENT = "replacement"
    REQUEST_EVIDENCE = "request_evidence"
    MANUAL_REVIEW = "manual_review"


@dataclass(frozen=True)
class PolicyFacts:
    """Raw facts the caller (eventually: the Coordinator agent) supplies. Deliberately raw,
    not pre-computed — e.g. `delivered_at` + `evaluated_at` go in, not a pre-computed
    `within_window` bool. Threshold/window/category-eligibility math belongs inside the
    engine, not scattered into whichever agent happens to call it (see decision-matrix.md
    §3 "store as data, not code" principle)."""

    order_valid: bool
    payment_valid: bool
    category: Category
    claim_type: ClaimType
    item_price: Decimal
    delivered_at: datetime
    evidence_sufficient: bool
    evaluated_at: datetime


@dataclass(frozen=True)
class PolicyResult:
    outcome: DecisionOutcome
    matched_rule_row: str  # e.g. "row_4" — cites decision-matrix.md, for audit traceability
    reasoning_hint: str    # short internal note; the Decision agent turns this into customer prose
    confidence: int        # 0-100, computed here (decision-matrix.md §7) — never guessed by the LLM
