"""
One test per decision-table row reachable in v1 (decision-matrix.md §10, prd.md §6 NFR
"Testability"). Uses dataclasses.replace() on a single base fixture so each test only states
the field(s) that actually matter for that row - everything else stays at an unambiguous
"happy path" default.
"""
import dataclasses
from datetime import datetime
from decimal import Decimal

import pytest

from policy_engine import config
from policy_engine.engine import _apply_low_confidence_override, _terminal_outcome, evaluate
from policy_engine.types import Category, ClaimType, DecisionOutcome, PolicyFacts, PolicyResult

EVALUATED_AT = datetime(2026, 7, 3, 12, 0, 0)


def make_facts(**overrides) -> PolicyFacts:
    base = PolicyFacts(
        order_valid=True,
        payment_valid=True,
        category=Category.APPAREL_LIFESTYLE,
        claim_type=ClaimType.DAMAGED,
        item_price=Decimal("1500"),          # well under apparel's 4000 high-value threshold
        delivered_at=datetime(2026, 6, 30, 12, 0, 0),  # 3 days before EVALUATED_AT, within 10-day window
        evidence_sufficient=True,
        evaluated_at=EVALUATED_AT,
    )
    return dataclasses.replace(base, **overrides)


def test_row_1_invalid_order_is_rejected():
    result = evaluate(make_facts(order_valid=False))
    assert result.outcome == DecisionOutcome.REJECT_REFUND
    assert result.matched_rule_row == "row_1"


def test_row_1b_invalid_payment_goes_to_manual_review():
    result = evaluate(make_facts(payment_valid=False))
    assert result.outcome == DecisionOutcome.MANUAL_REVIEW
    assert result.matched_rule_row == "row_1b"


def test_row_4_window_expired_is_rejected():
    result = evaluate(make_facts(delivered_at=datetime(2026, 6, 20, 12, 0, 0)))  # 13 days ago > 10-day window
    assert result.outcome == DecisionOutcome.REJECT_REFUND
    assert result.matched_rule_row == "row_4"


def test_row_4_boundary_exactly_on_window_is_still_valid():
    # Delivered exactly `window_days` ago should NOT be rejected (<=, not <).
    result = evaluate(make_facts(delivered_at=datetime(2026, 6, 23, 12, 0, 0)))  # exactly 10 days ago
    assert result.outcome != DecisionOutcome.REJECT_REFUND


def test_row_5_missing_evidence_requests_it():
    result = evaluate(make_facts(evidence_sufficient=False))
    assert result.outcome == DecisionOutcome.REQUEST_EVIDENCE
    assert result.matched_rule_row == "row_5"


def test_row_8_high_value_apparel_goes_to_manual_review():
    result = evaluate(make_facts(item_price=Decimal("5000")))  # >= 4000 threshold
    assert result.outcome == DecisionOutcome.MANUAL_REVIEW
    assert result.matched_rule_row == "row_8"


def test_row_8_high_value_electronics_goes_to_manual_review():
    result = evaluate(
        make_facts(
            category=Category.SMALL_ELECTRONICS,
            item_price=Decimal("16000"),  # >= 15000 threshold
            delivered_at=datetime(2026, 6, 30, 12, 0, 0),  # within 7-day window
        )
    )
    assert result.outcome == DecisionOutcome.MANUAL_REVIEW
    assert result.matched_rule_row == "row_8"


def test_row_11_size_fit_on_apparel_is_exchange():
    result = evaluate(make_facts(claim_type=ClaimType.SIZE_FIT))
    assert result.outcome == DecisionOutcome.EXCHANGE
    assert result.matched_rule_row == "row_11"


def test_row_13_clean_apparel_claim_is_approved():
    result = evaluate(make_facts())
    assert result.outcome == DecisionOutcome.APPROVE_REFUND
    assert result.matched_rule_row == "row_13"


def test_row_10_clean_electronics_claim_is_replacement_not_refund():
    result = evaluate(
        make_facts(
            category=Category.SMALL_ELECTRONICS,
            item_price=Decimal("8000"),  # under the 15000 threshold
            delivered_at=datetime(2026, 6, 30, 12, 0, 0),  # within 7-day window
        )
    )
    assert result.outcome == DecisionOutcome.REPLACEMENT
    assert result.matched_rule_row == "row_10"


def test_unknown_category_is_defensive_manual_review(monkeypatch):
    monkeypatch.setitem(config.CATEGORY_POLICIES, "apparel_lifestyle", None)
    monkeypatch.delitem(config.CATEGORY_POLICIES, "apparel_lifestyle")
    result = evaluate(make_facts())
    assert result.outcome == DecisionOutcome.MANUAL_REVIEW
    assert result.matched_rule_row == "row_3_unknown_category"


def test_confidence_stays_full_for_a_clean_case():
    result = evaluate(make_facts())
    assert result.confidence == 100


def test_confidence_drops_when_window_boundary_is_borderline():
    result = evaluate(make_facts(delivered_at=datetime(2026, 6, 23, 12, 0, 0)))  # exactly 10 days ago
    assert result.confidence == 85  # 100 - 15 for being within 1 day of the window edge


def test_low_confidence_override_forces_manual_review():
    # v1 only implements 2 borderline signals (window edge, price edge), 15 points each, so
    # evaluate() can never actually reach <60% today (max deduction is 30, floor is 40 -
    # but the floor itself sits below 60, so this IS reachable if both signals fire at once
    # AND floor doesn't clip it - verified via direct override-function test since crafting
    # real facts that hit exactly <60 depends on floor/threshold interaction, not worth
    # over-fitting the fixture to; the override logic itself is what needs verifying here).
    low_confidence_result = PolicyResult(
        outcome=DecisionOutcome.APPROVE_REFUND, matched_rule_row="row_13", reasoning_hint="test", confidence=50
    )
    overridden = _apply_low_confidence_override(low_confidence_result)
    assert overridden.outcome == DecisionOutcome.MANUAL_REVIEW
    assert overridden.matched_rule_row == "row_13_low_confidence_override"


def test_low_confidence_override_is_a_noop_when_already_manual_review():
    result = PolicyResult(
        outcome=DecisionOutcome.MANUAL_REVIEW, matched_rule_row="row_8", reasoning_hint="test", confidence=50
    )
    unchanged = _apply_low_confidence_override(result)
    assert unchanged.matched_rule_row == "row_8"  # not renamed - no double-jeopardy


def test_terminal_outcome_safety_net_for_category_with_no_allowed_actions():
    # Unreachable through evaluate() with v1's real categories (both allow at least one
    # action) - tests the defensive fallback in isolation.
    empty_policy = config.CategoryPolicy(
        window_days=10, allowed_actions=frozenset(), high_value_threshold=Decimal("999999")
    )
    result = _terminal_outcome(make_facts(), empty_policy, confidence=100)
    assert result.outcome == DecisionOutcome.MANUAL_REVIEW
    assert result.matched_rule_row == "row_fallback"
