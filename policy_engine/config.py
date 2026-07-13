"""
Category policy config — data, not code (decision-matrix.md §3: "store as data ... not
code, so it can change without redeploying the agent"). Adding a category means adding an
entry here, not adding a new if/elif branch to engine.py.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CategoryPolicy:
    window_days: int
    allowed_actions: frozenset[str]  # subset of {"refund", "replacement", "exchange"}
    # v1 placeholder: a flat ₹ threshold per category, NOT the category-relative p90-percentile
    # design from decision-matrix.md §2/§3 — that needs real price-distribution data this
    # project doesn't have yet (prd.md §7, explicit v1 deferral). Revisit before v2.
    high_value_threshold: Decimal


CATEGORY_POLICIES: dict[str, CategoryPolicy] = {
    "apparel_lifestyle": CategoryPolicy(
        window_days=10,
        allowed_actions=frozenset({"refund", "replacement", "exchange"}),
        high_value_threshold=Decimal("4000"),
    ),
    "small_electronics": CategoryPolicy(
        window_days=7,
        allowed_actions=frozenset({"replacement"}),
        high_value_threshold=Decimal("15000"),
    ),
}
