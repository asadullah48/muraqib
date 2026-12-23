"""The evidence projection shared by the case response and approval screen."""
from copy import deepcopy

from .models import canonical_json, sha256_hex

# Workflow status, current approvals and timestamps are not invoice evidence.
# Their changes must not invalidate an otherwise unchanged evidence review.
EVIDENCE_FIELDS = (
    "invoice_id", "vendor", "amount", "currency", "purchase_order", "delivery_note",
    "invoice", "documents", "discrepancies", "recommendation", "gateway", "proposal",
)


def evidence_snapshot(detail: dict) -> dict:
    return deepcopy({key: detail[key] for key in EVIDENCE_FIELDS})


def evidence_hash(snapshot: dict) -> str:
    return sha256_hex(canonical_json(snapshot))
