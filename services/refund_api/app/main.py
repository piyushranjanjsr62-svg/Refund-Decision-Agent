import uuid

from fastapi import Depends, FastAPI, Query
from sqlalchemy.orm import Session

from agents.graph import refund_decision_graph
from common.db import get_db
from common.errors import api_error
from common.idempotency import compute_claim_hash
from services.refund_api.app.models import Decision, DecisionOutcome, DecisionStatus
from services.refund_api.app.schemas import (
    DecisionOut,
    EvidenceSubmissionIn,
    RefundRequestIn,
    ReviewIn,
)

app = FastAPI(title="Refund API")


def _status_for_outcome(outcome: str) -> DecisionStatus:
    return (
        DecisionStatus.PENDING_REVIEW
        if outcome == DecisionOutcome.MANUAL_REVIEW.value
        else DecisionStatus.RESOLVED
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/refund-requests", response_model=DecisionOut)
def submit_refund_request(payload: RefundRequestIn, db: Session = Depends(get_db)):
    claim_hash = compute_claim_hash(payload.claim_text)

    existing = (
        db.query(Decision)
        .filter(Decision.order_item_id == payload.order_item_id, Decision.claim_hash == claim_hash)
        .first()
    )
    if existing is not None:
        # api-spec.md §5: idempotent resubmission is a 200 with the existing decision, not
        # an error - from the caller's perspective this is success, not a failure to handle.
        result = DecisionOut.model_validate(existing)
        result.already_processed = True
        return result

    final_state = refund_decision_graph.invoke(
        {
            "order_id": str(payload.order_id),
            "order_item_id": str(payload.order_item_id),
            "claim_text": payload.claim_text,
            "claim_type": payload.claim_type.value,
            "evidence_provided": payload.evidence_provided,
        }
    )
    decision_data = final_state["decision"]

    decision = Decision(
        order_id=payload.order_id,
        order_item_id=payload.order_item_id,
        claim_type=payload.claim_type,
        claim_text=payload.claim_text,
        claim_hash=claim_hash,
        outcome=DecisionOutcome(decision_data["outcome"]),
        confidence=decision_data["confidence"],
        evidence=decision_data["evidence"],
        reasoning=decision_data["reasoning"],
        next_action=decision_data["next_action"],
        matched_rule_row=decision_data["matched_rule_row"],
        status=_status_for_outcome(decision_data["outcome"]),
    )
    db.add(decision)
    db.commit()
    db.refresh(decision)
    return decision


@app.post("/refund-requests/{decision_id}/evidence", response_model=DecisionOut)
def submit_evidence(decision_id: uuid.UUID, payload: EvidenceSubmissionIn, db: Session = Depends(get_db)):
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise api_error(404, "DECISION_NOT_FOUND", f"No decision with id {decision_id}")
    if decision.outcome != DecisionOutcome.REQUEST_EVIDENCE:
        raise api_error(
            409,
            "EVIDENCE_NOT_REQUESTED",
            f"Decision {decision_id} has outcome '{decision.outcome.value}', not request_evidence "
            "— there's nothing pending to attach evidence to.",
        )

    # Re-run the SAME graph the original submission used, from the stored facts (not the
    # request body - the customer doesn't resend their whole claim) - only evidence_provided
    # flips from False to True, which is exactly what run_policy's row_5 check is watching for.
    final_state = refund_decision_graph.invoke(
        {
            "order_id": str(decision.order_id),
            "order_item_id": str(decision.order_item_id),
            "claim_text": decision.claim_text,
            "claim_type": decision.claim_type.value,
            "evidence_provided": True,
        }
    )
    decision_data = final_state["decision"]

    # Update the existing row in place - this is the same claim's second act, not a new one.
    decision.outcome = DecisionOutcome(decision_data["outcome"])
    decision.confidence = decision_data["confidence"]
    decision.evidence = {
        **decision_data["evidence"],
        "evidence_submission": {
            "evidence_description": payload.evidence_description,
            "evidence_url": payload.evidence_url,
        },
    }
    decision.reasoning = decision_data["reasoning"]
    decision.next_action = decision_data["next_action"]
    decision.matched_rule_row = decision_data["matched_rule_row"]
    decision.status = _status_for_outcome(decision_data["outcome"])

    db.commit()
    db.refresh(decision)
    return decision


@app.get("/refund-requests/{decision_id}", response_model=DecisionOut)
def get_decision(decision_id: uuid.UUID, db: Session = Depends(get_db)):
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise api_error(404, "DECISION_NOT_FOUND", f"No decision with id {decision_id}")
    return decision


@app.get("/refund-requests", response_model=list[DecisionOut])
def list_decisions(status: DecisionStatus | None = Query(default=None), db: Session = Depends(get_db)):
    query = db.query(Decision)
    if status is not None:
        query = query.filter(Decision.status == status)
    return query.order_by(Decision.created_at.desc()).all()


@app.post("/refund-requests/{decision_id}/review", response_model=DecisionOut)
def review_decision(decision_id: uuid.UUID, payload: ReviewIn, db: Session = Depends(get_db)):
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise api_error(404, "DECISION_NOT_FOUND", f"No decision with id {decision_id}")
    if decision.status != DecisionStatus.PENDING_REVIEW:
        raise api_error(
            409,
            "ALREADY_RESOLVED",
            f"Decision {decision_id} is already '{decision.status.value}', not pending review",
        )

    decision.status = DecisionStatus.RESOLVED
    decision.evidence = {
        **decision.evidence,
        "human_review": {"approved": payload.approved, "reviewer_note": payload.reviewer_note},
    }
    db.commit()
    db.refresh(decision)
    return decision
