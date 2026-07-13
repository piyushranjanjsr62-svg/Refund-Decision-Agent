"""
Shared state that flows through every node in the graph. `total=False` because each node
only fills in the keys it's responsible for — LangGraph merges each node's returned dict
into the running state rather than requiring the whole shape upfront.

`fetch_order_item` and `fetch_payment` run in the same "superstep" (both start from START,
agents/graph.py) - LangGraph runs them concurrently against the SAME pre-step state
snapshot, so neither can see the other's result mid-step. This means `error` can be written
by BOTH in the same step (e.g. both services down at once), and LangGraph requires an
explicit merge strategy (`Annotated[..., reducer]`) for any key more than one node might
write to concurrently - without one, it raises InvalidUpdateError rather than guessing which
write wins. Every other key here is written by exactly one node, so no reducer is needed.
"""
from typing import Annotated, Any, TypedDict


def _merge_error_messages(existing: str | None, new: str | None) -> str | None:
    if existing and new:
        return f"{existing}; {new}"
    return existing or new


class RefundRequestState(TypedDict, total=False):
    # Input — set once, before the graph runs (agents/graph.py's invoke() caller).
    order_id: str
    order_item_id: str
    claim_text: str
    claim_type: str
    evidence_provided: bool

    # Set by fetch_order_item (agents/nodes.py)
    order_valid: bool
    order_item_detail: dict[str, Any]

    # Set by fetch_payment
    payment_valid: bool
    payment_detail: dict[str, Any]

    # Set by fetch_order_item / fetch_payment on failure — short-circuits downstream nodes
    # to a Manual Review path rather than guessing (architecture.md §6). Needs a reducer -
    # see module docstring.
    error: Annotated[str, _merge_error_messages]

    # Set by run_policy (wraps policy_engine.evaluate — deterministic, no LLM)
    policy_outcome: str
    policy_matched_row: str
    policy_reasoning_hint: str
    policy_confidence: int

    # Set by make_decision (the one node that calls the LLM)
    decision: dict[str, Any]
