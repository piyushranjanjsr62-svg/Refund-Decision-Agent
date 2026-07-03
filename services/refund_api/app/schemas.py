"""Pydantic request/response contracts for the Refund API — see docs/api-spec.md §4."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from services.refund_api.app.models import ClaimType, DecisionOutcome, DecisionStatus


class RefundRequestIn(BaseModel):
    order_id: uuid.UUID
    order_item_id: uuid.UUID
    claim_text: str
    claim_type: ClaimType


class EvidenceSubmissionIn(BaseModel):
    evidence_description: str
    evidence_url: str | None = None


class ReviewIn(BaseModel):
    approved: bool
    reviewer_note: str


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    order_item_id: uuid.UUID
    claim_type: ClaimType
    outcome: DecisionOutcome
    confidence: int
    evidence: dict[str, Any]
    reasoning: str
    next_action: str
    matched_rule_row: str | None
    status: DecisionStatus
    created_at: datetime
    already_processed: bool = False  # set True only on an idempotent-duplicate hit (api-spec.md §5)
