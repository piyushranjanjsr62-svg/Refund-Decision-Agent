"""
Tests make_decision with a fake LLM injected via the `llm` parameter - no real Anthropic
API key or network call needed. Focus: the outcome/confidence/matched_rule_row in the final
`decision` dict come from state (i.e. from the Policy Engine), never from the fake LLM's
response, proving the LLM structurally cannot change them.
"""
from agents.decision_node import DecisionNarrative, make_decision


class FakeStructuredLLM:
    def __init__(self, narrative: DecisionNarrative):
        self._narrative = narrative
        self.received_messages = None

    def invoke(self, messages):
        self.received_messages = messages
        return self._narrative


class FakeLLM:
    def __init__(self, narrative: DecisionNarrative):
        self.structured = FakeStructuredLLM(narrative)

    def with_structured_output(self, schema):
        assert schema is DecisionNarrative
        return self.structured


class AlwaysFailingStructuredLLM:
    def __init__(self):
        self.call_count = 0

    def invoke(self, messages):
        self.call_count += 1
        raise RuntimeError("Anthropic API unreachable")


class AlwaysFailingLLM:
    def __init__(self):
        self.structured = AlwaysFailingStructuredLLM()

    def with_structured_output(self, schema):
        return self.structured


def test_make_decision_uses_policy_outcome_not_llm_opinion():
    narrative = DecisionNarrative(
        evidence_summary=["Delivered 3 days ago", "Category: apparel_lifestyle"],
        reasoning="Your item qualifies for a refund under our return policy.",
        next_action="1. We'll process your refund within 5-7 business days.",
    )
    fake_llm = FakeLLM(narrative)

    state = {
        "policy_outcome": "approve_refund",
        "policy_confidence": 100,
        "policy_matched_row": "row_13",
        "policy_reasoning_hint": "Claim passes all checks; category allows a straight refund.",
        "claim_text": "It's damaged",
        "claim_type": "damaged",
        "order_item_detail": {"category": "apparel_lifestyle"},
        "payment_detail": {"status": "captured"},
    }

    result = make_decision(state, llm=fake_llm)

    decision = result["decision"]
    # These three MUST come from state (the Policy Engine), not be re-derived by the LLM.
    assert decision["outcome"] == "approve_refund"
    assert decision["confidence"] == 100
    assert decision["matched_rule_row"] == "row_13"
    # The LLM only supplies the prose.
    assert decision["reasoning"] == narrative.reasoning
    assert decision["next_action"] == narrative.next_action
    assert decision["evidence"]["summary"] == narrative.evidence_summary


def test_make_decision_prompt_never_asks_llm_to_pick_an_outcome():
    narrative = DecisionNarrative(evidence_summary=[], reasoning="x", next_action="y")
    fake_llm = FakeLLM(narrative)
    state = {
        "policy_outcome": "reject_refund",
        "policy_confidence": 100,
        "policy_matched_row": "row_4",
        "policy_reasoning_hint": "Window expired.",
        "claim_text": "too late I know",
        "claim_type": "damaged",
        "order_item_detail": {},
        "payment_detail": {},
    }

    make_decision(state, llm=fake_llm)

    system_message, human_message = fake_llm.structured.received_messages
    assert "already made" in human_message[1]
    assert "you are not deciding" in system_message[1].lower()


def test_make_decision_falls_back_to_manual_review_when_llm_fails_twice():
    failing_llm = AlwaysFailingLLM()
    state = {
        "policy_outcome": "approve_refund",  # what the Policy Engine decided...
        "policy_confidence": 90,
        "policy_matched_row": "row_13",
        "policy_reasoning_hint": "Claim passes all checks.",
        "claim_text": "It's damaged",
        "claim_type": "damaged",
        "order_item_detail": {"category": "apparel_lifestyle"},
        "payment_detail": {"status": "captured"},
    }

    result = make_decision(state, llm=failing_llm)

    # ...but since the explanation step failed twice, the SYSTEM falls back to Manual Review
    # rather than silently using policy_outcome with no human-readable explanation.
    assert failing_llm.structured.call_count == 2  # retried exactly once, not more
    assert result["decision"]["outcome"] == "manual_review"
    assert "queued for manual review" in result["decision"]["next_action"]
