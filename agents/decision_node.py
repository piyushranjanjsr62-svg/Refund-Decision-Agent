"""
The only node in this graph that calls an LLM. Its job is narrow and deliberately
constrained: the Policy Engine has already decided the outcome and confidence
(deterministically, before this node ever runs) - the LLM is only asked to explain that
decision in plain language (evidence summary, reasoning, next action), following the prompt
patterns from agent-design.md §7 (plain language, no internal jargon, collaborative tone,
numbered next steps).

The LLM is structurally incapable of changing the outcome: DecisionNarrative (the schema it
must return) has no `outcome` or `confidence` field at all.
"""
import os

from langchain_anthropic import ChatAnthropic
from pydantic import BaseModel, Field

from agents.state import RefundRequestState

DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")

SYSTEM_PROMPT = """You are the Decision agent for a D2C refund system. A deterministic policy \
engine has ALREADY decided the outcome below - you are not deciding anything, only explaining \
it clearly to the customer.

Rules for your explanation (see agent-design.md for the full rationale):
- Plain language, no internal jargon (never mention "row_13" or "policy engine" to the customer)
- Keep reasoning under 5 sentences
- next_action should read like a numbered checklist a customer could summarize to a friend
- If this is an exception to normal policy, say so is a one-time courtesy, not a new policy
- Evidence requests should sound collaborative ("so we can resolve this faster"), never accusatory
"""


class DecisionNarrative(BaseModel):
    """What the LLM produces. Deliberately excludes `outcome` and `confidence` - those are
    set by the Policy Engine and must never be re-decided or restated differently here."""

    evidence_summary: list[str] = Field(description="Short bullet points of the facts used")
    reasoning: str = Field(description="Plain-language explanation, under 5 sentences")
    next_action: str = Field(description="Numbered next steps for the customer")


def _get_llm() -> ChatAnthropic:
    return ChatAnthropic(model=DEFAULT_MODEL, temperature=0)


def make_decision(state: RefundRequestState, llm: ChatAnthropic | None = None) -> dict:
    llm = llm or _get_llm()
    structured_llm = llm.with_structured_output(DecisionNarrative)
    messages = [("system", SYSTEM_PROMPT), ("human", _build_prompt(state))]

    narrative = _invoke_with_one_retry(structured_llm, messages)
    if narrative is None:
        # architecture.md §6: LLM failures fall back to Manual Review with the raw facts
        # attached, not a crash - a human can still act even if only the prose step failed.
        return {
            "decision": {
                "outcome": "manual_review",
                "confidence": state.get("policy_confidence", 0),
                "matched_rule_row": state.get("policy_matched_row"),
                "evidence": {
                    "summary": ["Automated explanation generation failed."],
                    "order_item": state.get("order_item_detail"),
                    "payment": state.get("payment_detail"),
                },
                "reasoning": "The system determined an outcome but could not generate a plain-language explanation.",
                "next_action": "This case has been queued for manual review.",
            }
        }

    return {
        "decision": {
            "outcome": state["policy_outcome"],
            "confidence": state["policy_confidence"],
            "matched_rule_row": state["policy_matched_row"],
            "evidence": {
                "summary": narrative.evidence_summary,
                "order_item": state.get("order_item_detail"),
                "payment": state.get("payment_detail"),
            },
            "reasoning": narrative.reasoning,
            "next_action": narrative.next_action,
        }
    }


def _invoke_with_one_retry(structured_llm, messages) -> DecisionNarrative | None:
    for _attempt in range(2):
        try:
            return structured_llm.invoke(messages)
        except Exception:  # noqa: BLE001 - any LLM/network failure triggers the documented
            # fallback below, not a crashed request; this is the one deliberate broad catch
            # in the codebase, and it's a resilience boundary, not a way to hide bugs.
            continue
    return None


def _build_prompt(state: RefundRequestState) -> str:
    return f"""Decision already made: {state['policy_outcome']}
Internal reasoning for that decision: {state['policy_reasoning_hint']}

Customer's claim: "{state['claim_text']}" (classified as {state['claim_type']})
Order item: {state.get('order_item_detail')}
Payment: {state.get('payment_detail')}

Write the evidence_summary, reasoning, and next_action for this decision."""
