"""Convert a typed investigator recommendation into a non-executing proposal."""
from __future__ import annotations

from datetime import datetime

from .investigator import InvestigatorRecommendation
from .matching import MatchResult
from .models import Invoice, Proposal, canonical_json, sha256_hex


def build_proposal(
    recommendation: InvestigatorRecommendation,
    *,
    invoice: Invoice,
    match_result: MatchResult,
    proposal_id: str,
    policy_version: str,
    idempotency_key: str,
    created_at: datetime,
) -> Proposal:
    evidence_hash = sha256_hex(
        canonical_json(
            {
                "match_result": match_result.model_dump(mode="json"),
                "citations": [
                    citation.model_dump(mode="json")
                    for citation in recommendation.citations
                ],
            }
        )
    )
    return Proposal(
        proposal_id=proposal_id,
        action=recommendation.action,
        invoice_id=invoice.invoice_id,
        vendor_id=invoice.vendor_id,
        amount=invoice.total,
        currency=invoice.currency,
        evidence_hash=evidence_hash,
        policy_version=policy_version,
        idempotency_key=idempotency_key,
        created_at=created_at,
    )

