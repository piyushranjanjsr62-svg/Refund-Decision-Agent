import uuid

from fastapi import Depends, FastAPI, Query
from sqlalchemy.orm import Session

from common.db import get_db
from common.errors import api_error
from services.refund_api.app.models import Decision, DecisionStatus
from services.refund_api.app.schemas import (
    DecisionOut,
    EvidenceSubmissionIn,
    RefundRequestIn,
    ReviewIn,
)

app = FastAPI(title="Refund API")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/refund-requests", response_model=DecisionOut)
def submit_refund_request(payload: RefundRequestIn):
    """Contract defined now; logic lands once the Policy Engine and LangGraph agents exist
    (docs/learning-roadmap.md Phases 5 & 7). See docs/api-spec.md §4 for why this is a 501,
    not a fake stubbed decision."""
    raise api_error(
        501,
        "NOT_IMPLEMENTED",
        "Decision-making isn't wired up yet — needs the Policy Engine and Coordinator/Decision agents.",
    )


@app.post("/refund-requests/{decision_id}/evidence", response_model=DecisionOut)
def submit_evidence(decision_id: uuid.UUID, payload: EvidenceSubmissionIn):
    """Same as POST /refund-requests — needs the agent graph to actually re-evaluate."""
    raise api_error(
        501,
        "NOT_IMPLEMENTED",
        "Evidence re-submission isn't wired up yet — needs the agent graph to re-run.",
    )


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
