"""
Runs the actual compiled graph (agents.graph.refund_decision_graph) end-to-end with httpx
and the LLM both mocked - proves the fan-out/fan-in wiring and full state handoff work, not
just each node in isolation.
"""
from datetime import datetime, timedelta

import httpx

from agents import decision_node
from agents.decision_node import DecisionNarrative
from agents.graph import refund_decision_graph
from tests.agents.test_decision_node import FakeLLM
from tests.agents.test_nodes import FakeResponse


def test_full_graph_happy_path(monkeypatch):
    def fake_get(url, timeout):
        if "/orders/" in url:
            return FakeResponse(
                200,
                {
                    "category": "apparel_lifestyle",
                    "item_price": "1500",
                    # 5 days ago, relative to whenever this test runs - see test_nodes.py's
                    # matching fix for why this can't be a hardcoded absolute date.
                    "delivered_at": (datetime.utcnow() - timedelta(days=5)).isoformat(),
                },
            )
        if "/payments/" in url:
            return FakeResponse(200, {"status": "captured"})
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(
        decision_node,
        "_get_llm",
        lambda: FakeLLM(
            DecisionNarrative(
                evidence_summary=["Delivered within window", "Payment captured via UPI"],
                reasoning="Your damaged item claim qualifies for a refund.",
                next_action="1. Refund will be issued to your original payment method within 5-7 days.",
            )
        ),
    )

    final_state = refund_decision_graph.invoke(
        {
            "order_id": "11111111-1111-1111-1111-111111111111",
            "order_item_id": "22222222-2222-2222-2222-222222222222",
            "claim_text": "My shirt arrived torn",
            "claim_type": "damaged",
            "evidence_provided": True,
        }
    )

    decision = final_state["decision"]
    assert decision["outcome"] == "approve_refund"
    assert decision["matched_rule_row"] == "row_13"
    assert decision["confidence"] == 100
    assert "refund" in decision["next_action"].lower()


def test_full_graph_routes_service_failure_to_manual_review(monkeypatch):
    def fake_get_order_down(url, timeout):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "get", fake_get_order_down)
    monkeypatch.setattr(
        decision_node,
        "_get_llm",
        lambda: FakeLLM(DecisionNarrative(evidence_summary=[], reasoning="System issue.", next_action="We're looking into it.")),
    )

    final_state = refund_decision_graph.invoke(
        {
            "order_id": "11111111-1111-1111-1111-111111111111",
            "order_item_id": "22222222-2222-2222-2222-222222222222",
            "claim_text": "My shirt arrived torn",
            "claim_type": "damaged",
            "evidence_provided": True,
        }
    )

    assert final_state["decision"]["outcome"] == "manual_review"
    assert final_state["decision"]["matched_rule_row"] == "error_fallback"
