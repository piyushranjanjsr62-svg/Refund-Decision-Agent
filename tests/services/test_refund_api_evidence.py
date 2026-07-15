"""
Tests for submit_evidence (services/refund_api/app/main.py). Calls the endpoint function
directly with a fake DB session rather than FastAPI's TestClient, since the Decision model
uses Postgres-only column types (JSONB, native enums via pg_enum) that don't work against
SQLite - see docs/db-design.md. The live re-evaluation path is exercised manually against the
real services instead (curl, real Postgres), not in this automated suite.
"""
import uuid

import pytest
from fastapi import HTTPException

from services.refund_api.app import main
from services.refund_api.app.models import ClaimType, Decision, DecisionOutcome, DecisionStatus
from services.refund_api.app.schemas import EvidenceSubmissionIn


class FakeDB:
    """Stands in for the SQLAlchemy Session - submit_evidence only ever calls .get/.commit/
    .refresh on it, so that's all this fake needs to support."""

    def __init__(self, decision: Decision | None):
        self._decision = decision
        self.committed = False

    def get(self, model, decision_id):
        return self._decision

    def commit(self):
        self.committed = True

    def refresh(self, obj):
        pass


class FakeGraph:
    def __init__(self, final_state: dict):
        self._final_state = final_state
        self.last_invoke_input: dict | None = None

    def invoke(self, initial_state: dict) -> dict:
        self.last_invoke_input = initial_state
        return self._final_state


def _make_decision(outcome: DecisionOutcome = DecisionOutcome.REQUEST_EVIDENCE) -> Decision:
    return Decision(
        id=uuid.uuid4(),
        order_id=uuid.uuid4(),
        order_item_id=uuid.uuid4(),
        claim_type=ClaimType.DAMAGED,
        claim_text="The shirt has a small tear near the collar.",
        claim_hash="abc123",
        outcome=outcome,
        confidence=85,
        evidence={"summary": ["Needs photo evidence"]},
        reasoning="Claim needs evidence before it can be approved.",
        next_action="Please attach a photo showing the damage.",
        matched_rule_row="row_5",
        status=DecisionStatus.RESOLVED,
    )


def test_submit_evidence_404_when_decision_missing():
    db = FakeDB(decision=None)
    with pytest.raises(HTTPException) as exc_info:
        main.submit_evidence(uuid.uuid4(), EvidenceSubmissionIn(evidence_description="photo"), db)
    assert exc_info.value.status_code == 404


def test_submit_evidence_409_when_outcome_is_not_request_evidence():
    decision = _make_decision(outcome=DecisionOutcome.APPROVE_REFUND)
    db = FakeDB(decision=decision)
    with pytest.raises(HTTPException) as exc_info:
        main.submit_evidence(decision.id, EvidenceSubmissionIn(evidence_description="photo"), db)
    assert exc_info.value.status_code == 409


def test_submit_evidence_re_invokes_graph_from_stored_facts_not_the_request_body(monkeypatch):
    decision = _make_decision()
    db = FakeDB(decision=decision)
    fake_graph = FakeGraph(
        {
            "decision": {
                "outcome": "approve_refund",
                "confidence": 90,
                "matched_rule_row": "row_13",
                "evidence": {"summary": ["Photo confirms the damage"]},
                "reasoning": "The photo confirms the tear, so the refund is approved.",
                "next_action": "1. Your refund will be issued within 5-7 days.",
            }
        }
    )
    monkeypatch.setattr(main, "refund_decision_graph", fake_graph)

    main.submit_evidence(
        decision.id,
        EvidenceSubmissionIn(evidence_description="Photo of the tear"),
        db,
    )

    assert fake_graph.last_invoke_input == {
        "order_id": str(decision.order_id),
        "order_item_id": str(decision.order_item_id),
        "claim_text": decision.claim_text,
        "claim_type": decision.claim_type.value,
        "evidence_provided": True,
    }


def test_submit_evidence_updates_the_same_row_in_place(monkeypatch):
    decision = _make_decision()
    db = FakeDB(decision=decision)
    fake_graph = FakeGraph(
        {
            "decision": {
                "outcome": "approve_refund",
                "confidence": 90,
                "matched_rule_row": "row_13",
                "evidence": {"summary": ["Photo confirms the damage"]},
                "reasoning": "The photo confirms the tear, so the refund is approved.",
                "next_action": "1. Your refund will be issued within 5-7 days.",
            }
        }
    )
    monkeypatch.setattr(main, "refund_decision_graph", fake_graph)

    result = main.submit_evidence(
        decision.id,
        EvidenceSubmissionIn(evidence_description="Photo of the tear", evidence_url="https://example.com/p.jpg"),
        db,
    )

    assert result is decision  # same row, updated in place - not a new Decision
    assert result.outcome == DecisionOutcome.APPROVE_REFUND
    assert result.confidence == 90
    assert result.status == DecisionStatus.RESOLVED
    assert result.evidence["evidence_submission"] == {
        "evidence_description": "Photo of the tear",
        "evidence_url": "https://example.com/p.jpg",
    }
    assert db.committed is True


def test_submit_evidence_manual_review_outcome_sets_pending_review_status(monkeypatch):
    decision = _make_decision()
    db = FakeDB(decision=decision)
    fake_graph = FakeGraph(
        {
            "decision": {
                "outcome": "manual_review",
                "confidence": 40,
                "matched_rule_row": "row_8",
                "evidence": {"summary": ["Automated explanation generation failed."]},
                "reasoning": "The system determined an outcome but could not generate an explanation.",
                "next_action": "This case has been queued for manual review.",
            }
        }
    )
    monkeypatch.setattr(main, "refund_decision_graph", fake_graph)

    result = main.submit_evidence(decision.id, EvidenceSubmissionIn(evidence_description="photo"), db)
    assert result.status == DecisionStatus.PENDING_REVIEW
