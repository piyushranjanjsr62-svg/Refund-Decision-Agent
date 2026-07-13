"""
The Policy Engine: a pure function from PolicyFacts to PolicyResult. Implements the v1
subset of decision-matrix.md's table — see decision-matrix.md §10 for exactly which rows
are implemented and why the rest (fraud_score/trust_score rows, Store Credit) are deferred
to v2, once the Fraud/Customer agents exist to supply those facts.

Rules are evaluated in order; the first match wins (decision-matrix.md §5). This is
intentionally a straight sequence of if-statements, not a generic rule-registry
abstraction — 6 rules is easy to read top-to-bottom, and a registry would be solving a
problem this project doesn't have yet.

Confidence (decision-matrix.md §7) is computed here, deterministically — never by the LLM.
Letting the LLM invent a confidence score would be a backdoor way for it to influence the
outcome (since <60% confidence forces Manual Review), which is exactly what this whole
project is designed to prevent.
"""
from decimal import Decimal

from policy_engine.config import CATEGORY_POLICIES, CategoryPolicy
from policy_engine.types import DecisionOutcome, PolicyFacts, PolicyResult

CONFIDENCE_FLOOR = 40
LOW_CONFIDENCE_THRESHOLD = 60
BORDERLINE_PENALTY = 15


def evaluate(facts: PolicyFacts) -> PolicyResult:
    result = _match_rule(facts)
    return _apply_low_confidence_override(result)


def _match_rule(facts: PolicyFacts) -> PolicyResult:
    # Row 1 — invalid/duplicate order reference. Unambiguous, full confidence.
    if not facts.order_valid:
        return PolicyResult(
            outcome=DecisionOutcome.REJECT_REFUND,
            matched_rule_row="row_1",
            reasoning_hint="Order reference is invalid, cancelled, or already has a refund on record.",
            confidence=100,
        )

    # Row 1b — gap fix (decision-matrix.md §5): a data inconsistency, not a policy violation.
    if not facts.payment_valid:
        return PolicyResult(
            outcome=DecisionOutcome.MANUAL_REVIEW,
            matched_rule_row="row_1b",
            reasoning_hint="Order is valid but payment isn't — needs human verification, not a customer-caused rejection.",
            confidence=100,
        )

    category_policy = CATEGORY_POLICIES.get(facts.category.value)
    if category_policy is None:
        # Not one of v1's 2 in-scope categories. Should never happen given the Order Service
        # only seeds these 2 categories, but a Policy Engine must never silently guess.
        return PolicyResult(
            outcome=DecisionOutcome.MANUAL_REVIEW,
            matched_rule_row="row_3_unknown_category",
            reasoning_hint=f"Category '{facts.category.value}' has no policy configuration.",
            confidence=100,
        )

    days_since_delivery = (facts.evaluated_at - facts.delivered_at).days
    confidence = _compute_confidence(facts, category_policy, days_since_delivery)

    # Row 4 — return window expired.
    within_window = days_since_delivery <= category_policy.window_days
    if not within_window:
        return PolicyResult(
            outcome=DecisionOutcome.REJECT_REFUND,
            matched_rule_row="row_4",
            reasoning_hint=(
                f"Delivered {days_since_delivery} days ago; {facts.category.value}'s return "
                f"window is {category_policy.window_days} days."
            ),
            confidence=confidence,
        )

    # Row 5 — evidence/pickup-QC not yet sufficient.
    if not facts.evidence_sufficient:
        return PolicyResult(
            outcome=DecisionOutcome.REQUEST_EVIDENCE,
            matched_rule_row="row_5",
            reasoning_hint="Claim requires photo/video evidence or pickup QC before it can proceed.",
            confidence=confidence,
        )

    # Row 8 (v1 variant) — high-value line item, flat threshold (see config.py docstring).
    if facts.item_price >= category_policy.high_value_threshold:
        return PolicyResult(
            outcome=DecisionOutcome.MANUAL_REVIEW,
            matched_rule_row="row_8",
            reasoning_hint=(
                f"Item price {facts.item_price} meets/exceeds the {facts.category.value} "
                f"high-value threshold ({category_policy.high_value_threshold})."
            ),
            confidence=confidence,
        )

    # Terminal outcome — derived from category config's allowed_actions + claim_type
    # (decision-matrix.md §10: replaces the old separate rows 10/11/13 with one config-driven
    # lookup, since v1's category config already encodes which actions are even possible).
    return _terminal_outcome(facts, category_policy, confidence)


def _terminal_outcome(facts: PolicyFacts, category_policy: CategoryPolicy, confidence: int) -> PolicyResult:
    if facts.claim_type == facts.claim_type.SIZE_FIT and "exchange" in category_policy.allowed_actions:
        return PolicyResult(
            outcome=DecisionOutcome.EXCHANGE,
            matched_rule_row="row_11",
            reasoning_hint="Size/fit claim on a category that allows exchange.",
            confidence=confidence,
        )
    if "refund" in category_policy.allowed_actions:
        return PolicyResult(
            outcome=DecisionOutcome.APPROVE_REFUND,
            matched_rule_row="row_13",
            reasoning_hint="Claim passes all checks; category allows a straight refund.",
            confidence=confidence,
        )
    if "replacement" in category_policy.allowed_actions:
        return PolicyResult(
            outcome=DecisionOutcome.REPLACEMENT,
            matched_rule_row="row_10",
            reasoning_hint="Claim passes all checks; category is replacement-only (decision-matrix.md §3).",
            confidence=confidence,
        )
    # Safety net — shouldn't trigger for v1's 2 categories, both of which allow at least one action.
    return PolicyResult(
        outcome=DecisionOutcome.MANUAL_REVIEW,
        matched_rule_row="row_fallback",
        reasoning_hint=f"Category '{facts.category.value}' has no reachable terminal action configured.",
        confidence=confidence,
    )


def _compute_confidence(facts: PolicyFacts, category_policy: CategoryPolicy, days_since_delivery: int) -> int:
    """decision-matrix.md §7: start at 100, -15 per borderline signal, floor at 40. Only
    covers the 2 borderline signals v1 can actually detect (window edge, price edge) —
    fraud_score/trust_score borderlines are added once those facts exist (v2)."""
    confidence = 100

    if abs(days_since_delivery - category_policy.window_days) <= 1:
        confidence -= BORDERLINE_PENALTY

    threshold = category_policy.high_value_threshold
    if threshold > 0:
        distance_ratio = abs(facts.item_price - threshold) / threshold
        if distance_ratio <= Decimal("0.1"):
            confidence -= BORDERLINE_PENALTY

    return max(confidence, CONFIDENCE_FLOOR)


def _apply_low_confidence_override(result: PolicyResult) -> PolicyResult:
    """decision-matrix.md §7: "Below 60% confidence always forces Manual Review regardless
    of which row matched." Applied once, uniformly, after rule matching — not baked into
    every individual rule branch."""
    if result.confidence < LOW_CONFIDENCE_THRESHOLD and result.outcome != DecisionOutcome.MANUAL_REVIEW:
        return PolicyResult(
            outcome=DecisionOutcome.MANUAL_REVIEW,
            matched_rule_row=f"{result.matched_rule_row}_low_confidence_override",
            reasoning_hint=f"Low confidence ({result.confidence}%) on: {result.reasoning_hint}",
            confidence=result.confidence,
        )
    return result
