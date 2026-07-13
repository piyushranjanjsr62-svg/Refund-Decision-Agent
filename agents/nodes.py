"""
Graph nodes. Each is a plain function: (state) -> dict of keys to merge into state.

fetch_order_item and fetch_payment are the "tool agents" from agent-design.md — deterministic
HTTP calls, no LLM. run_policy wraps the Policy Engine (also no LLM — architecture.md D4).
make_decision (agents/decision_node.py) is the only node that calls an LLM.

A 404 from a service means the referenced order/payment genuinely doesn't exist — that's a
real fact (order_valid=False / payment_valid=False), not a failure, and the Policy Engine
already has rules for it (row_1, row_1b). A network error or 5xx is a different thing
entirely — the service might be fine but unreachable, so we can't safely conclude "invalid,"
only "unknown." That's `error`, which run_policy routes straight to Manual Review
(architecture.md §6: never silently guess when we can't verify).
"""
import os
from datetime import datetime
from decimal import Decimal

import httpx

from agents.state import RefundRequestState
from policy_engine.engine import evaluate
from policy_engine.types import Category, ClaimType, DecisionOutcome, PolicyFacts

ORDER_SERVICE_URL = os.environ.get("ORDER_SERVICE_URL", "http://localhost:8001")
PAYMENT_SERVICE_URL = os.environ.get("PAYMENT_SERVICE_URL", "http://localhost:8002")
REQUEST_TIMEOUT_SECONDS = 5.0


def fetch_order_item(state: RefundRequestState) -> dict:
    url = f"{ORDER_SERVICE_URL}/orders/{state['order_id']}/items/{state['order_item_id']}"
    try:
        response = httpx.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    except httpx.RequestError as exc:
        return {"error": f"Order Service unreachable: {exc}"}

    if response.status_code == 404:
        return {"order_valid": False}
    if response.status_code >= 500:
        return {"error": f"Order Service error: HTTP {response.status_code}"}

    response.raise_for_status()
    return {"order_valid": True, "order_item_detail": response.json()}


def fetch_payment(state: RefundRequestState) -> dict:
    # NOTE: in the compiled graph (agents/graph.py), this node and fetch_order_item both run
    # in the same LangGraph "superstep" (fan-out from START), reading the same pre-step state
    # snapshot - so this check can never actually see an error fetch_order_item just set in
    # the same step. It's live only when this function is called directly (as the unit tests
    # do) or if the graph topology ever changes to make these nodes sequential. Kept because
    # it's cheap and correct either way, not because it does anything in the current graph.
    if state.get("error"):
        return {}

    url = f"{PAYMENT_SERVICE_URL}/payments/by-order/{state['order_id']}"
    try:
        response = httpx.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    except httpx.RequestError as exc:
        return {"error": f"Payment Service unreachable: {exc}"}

    if response.status_code == 404:
        return {"payment_valid": False}
    if response.status_code >= 500:
        return {"error": f"Payment Service error: HTTP {response.status_code}"}

    response.raise_for_status()
    payment = response.json()
    return {"payment_valid": payment["status"] == "captured", "payment_detail": payment}


def run_policy(state: RefundRequestState) -> dict:
    """Wraps policy_engine.evaluate() — deterministic, no LLM (architecture.md D4). Builds
    PolicyFacts from whatever fetch_order_item/fetch_payment put in state."""
    if state.get("error"):
        return _manual_review_fallback(state["error"])

    order_item = state.get("order_item_detail")
    if state.get("order_valid", True) and order_item and order_item.get("delivered_at") is None:
        # Not yet delivered - decision-matrix.md row 2 ("undelivered, confirmed by Logistics")
        # needs the Logistics agent, which isn't in v1's scope. Rather than guess a window
        # calculation against a missing date, this is a Manual Review case for now.
        return _manual_review_fallback(
            "Order item has no delivery date yet - can't evaluate a return window without one."
        )

    # When order_valid is False, order_item is None - these placeholder values (category,
    # price, delivered_at) are never actually inspected, because evaluate() checks
    # order_valid first and returns immediately (policy_engine/engine.py's rule ordering).
    #
    # Naive UTC datetimes throughout (datetime.utcnow(), not datetime.now(timezone.utc)) -
    # matches the SQLAlchemy models (common/db.py, services/*/app/models.py all use naive
    # `default=datetime.utcnow`). Mixing naive and aware datetimes raises TypeError on
    # subtraction, which is exactly what policy_engine.evaluate() does with delivered_at.
    facts = PolicyFacts(
        order_valid=state.get("order_valid", True),
        payment_valid=state.get("payment_valid", True),
        category=Category(order_item["category"]) if order_item else Category.APPAREL_LIFESTYLE,
        claim_type=ClaimType(state["claim_type"]),
        item_price=Decimal(str(order_item["item_price"])) if order_item else Decimal("0"),
        delivered_at=(
            datetime.fromisoformat(order_item["delivered_at"]) if order_item else datetime.utcnow()
        ),
        evidence_sufficient=state.get("evidence_provided", False),
        evaluated_at=datetime.utcnow(),
    )
    result = evaluate(facts)
    return {
        "policy_outcome": result.outcome.value,
        "policy_matched_row": result.matched_rule_row,
        "policy_reasoning_hint": result.reasoning_hint,
        "policy_confidence": result.confidence,
    }


def _manual_review_fallback(reason: str) -> dict:
    return {
        "policy_outcome": DecisionOutcome.MANUAL_REVIEW.value,
        "policy_matched_row": "error_fallback",
        "policy_reasoning_hint": reason,
        "policy_confidence": 100,
    }
