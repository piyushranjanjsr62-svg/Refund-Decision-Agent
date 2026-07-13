"""
Builds and compiles the v1 agent graph:

        START
       /     \\
fetch_order_item  fetch_payment      <- run concurrently, independent of each other
       \\     /
      run_policy                      <- waits for both; deterministic, no LLM
          |
     make_decision                    <- the only LLM call
          |
         END

This is a fixed pipeline, not a dynamic LLM-routed graph - see agent-design.md's note on why
the Coordinator is deterministic orchestration in v1, not an LLM decision-maker. Fan-out for
the two fetches mirrors architecture.md §4 step 3 (they don't depend on each other).
"""
from langgraph.graph import END, START, StateGraph

from agents.decision_node import make_decision
from agents.nodes import fetch_order_item, fetch_payment, run_policy
from agents.state import RefundRequestState


def build_graph():
    graph = StateGraph(RefundRequestState)

    graph.add_node("fetch_order_item", fetch_order_item)
    graph.add_node("fetch_payment", fetch_payment)
    graph.add_node("run_policy", run_policy)
    graph.add_node("make_decision", make_decision)

    graph.add_edge(START, "fetch_order_item")
    graph.add_edge(START, "fetch_payment")
    graph.add_edge("fetch_order_item", "run_policy")
    graph.add_edge("fetch_payment", "run_policy")
    graph.add_edge("run_policy", "make_decision")
    graph.add_edge("make_decision", END)

    return graph.compile()


# Compiled once at import time - LangGraph graphs are stateless/reusable across invocations.
refund_decision_graph = build_graph()
