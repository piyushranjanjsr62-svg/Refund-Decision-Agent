"""Claim-hash computation for the (order_item_id, claim_hash) idempotency constraint —
see docs/db-design.md §2 and §5 for why this exists and how it's meant to behave."""
import hashlib


def compute_claim_hash(claim_text: str) -> str:
    normalized = claim_text.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
