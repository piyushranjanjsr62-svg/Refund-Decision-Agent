"""
Tests for the deterministic (non-LLM) nodes: fetch_order_item, fetch_payment, run_policy.
Mocks httpx.get directly - no live Order/Payment service needed.
"""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from agents.nodes import fetch_order_item, fetch_payment, run_policy


class FakeResponse:
    def __init__(self, status_code: int, json_body: dict | None = None):
        self.status_code = status_code
        self._json_body = json_body or {}

    def json(self):
        return self._json_body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=self)


# --- fetch_order_item ---------------------------------------------------------------


def test_fetch_order_item_success(monkeypatch):
    monkeypatch.setattr(
        httpx, "get", lambda url, timeout: FakeResponse(200, {"category": "apparel_lifestyle", "item_price": "1500"})
    )
    result = fetch_order_item({"order_id": "o1", "order_item_id": "i1"})
    assert result == {"order_valid": True, "order_item_detail": {"category": "apparel_lifestyle", "item_price": "1500"}}


def test_fetch_order_item_404_is_order_invalid_not_error(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, timeout: FakeResponse(404))
    result = fetch_order_item({"order_id": "o1", "order_item_id": "i1"})
    assert result == {"order_valid": False}
    assert "error" not in result


def test_fetch_order_item_server_error_is_a_real_error(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, timeout: FakeResponse(503))
    result = fetch_order_item({"order_id": "o1", "order_item_id": "i1"})
    assert "error" in result
    assert "order_valid" not in result


def test_fetch_order_item_network_failure_is_a_real_error(monkeypatch):
    def raise_network_error(url, timeout):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "get", raise_network_error)
    result = fetch_order_item({"order_id": "o1", "order_item_id": "i1"})
    assert "error" in result


# --- fetch_payment --------------------------------------------------------------------


def test_fetch_payment_success(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, timeout: FakeResponse(200, {"status": "captured", "amount_captured": "1500"}))
    result = fetch_payment({"order_id": "o1"})
    assert result["payment_valid"] is True
    assert result["payment_detail"]["status"] == "captured"


def test_fetch_payment_not_captured_is_payment_invalid(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, timeout: FakeResponse(200, {"status": "refunded"}))
    result = fetch_payment({"order_id": "o1"})
    assert result["payment_valid"] is False


def test_fetch_payment_skips_if_earlier_node_already_errored(monkeypatch):
    called = []
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: called.append(1))
    result = fetch_payment({"order_id": "o1", "error": "order service was down"})
    assert result == {}
    assert called == []  # never even attempted the HTTP call


# --- run_policy ------------------------------------------------------------------------


def test_run_policy_happy_path():
    state = {
        "order_valid": True,
        "payment_valid": True,
        "order_item_detail": {
            "category": "apparel_lifestyle",
            "item_price": "1500",
            # 5 days ago, relative to whenever this test actually runs - a hardcoded
            # absolute date here would silently go stale as real time passes it, exactly
            # like this test did before this fix (2026-07-13).
            "delivered_at": (datetime.utcnow() - timedelta(days=5)).isoformat(),
        },
        "claim_type": "damaged",
        "evidence_provided": True,
    }
    result = run_policy(state)
    assert result["policy_outcome"] == "approve_refund"
    assert result["policy_matched_row"] == "row_13"


def test_run_policy_routes_earlier_error_to_manual_review():
    result = run_policy({"error": "Payment Service unreachable: timeout"})
    assert result["policy_outcome"] == "manual_review"
    assert result["policy_matched_row"] == "error_fallback"


def test_run_policy_undelivered_item_is_manual_review():
    state = {
        "order_valid": True,
        "payment_valid": True,
        "order_item_detail": {"category": "apparel_lifestyle", "item_price": "1500", "delivered_at": None},
        "claim_type": "damaged",
        "evidence_provided": True,
    }
    result = run_policy(state)
    assert result["policy_outcome"] == "manual_review"


def test_run_policy_invalid_order_short_circuits_without_order_item_detail():
    # order_valid=False, order_item_detail deliberately absent - placeholder values inside
    # run_policy must never blow up building PolicyFacts.
    result = run_policy({"order_valid": False, "claim_type": "damaged"})
    assert result["policy_outcome"] == "reject_refund"
    assert result["policy_matched_row"] == "row_1"
