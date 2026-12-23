"""Deterministic supplier duplicate review; the decision is recorded in the supplied ledger.

The ledger persists only if the caller passes a file-backed one (Ledger defaults to :memory:).

HOLD is a review decision; AP writes still go through the existing commit gate.
"""
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .ledger import Ledger
from .matching import (
    InvoiceHeader, NEAR_DUPLICATE_NAME_THRESHOLD, NEAR_DUPLICATE_WINDOW_DAYS,
    near_duplicate_supplier,
)
from .models import Discrepancy


class SupplierDuplicateReview(BaseModel):
    model_config = ConfigDict(frozen=True)
    decision: Literal["HOLD", "CLEAR"]
    reason_code: Literal["NEAR_DUPLICATE_SUPPLIER"] | None
    discrepancies: tuple[Discrepancy, ...]


def review_supplier_duplicates(
    current: InvoiceHeader,
    prior: Iterable[InvoiceHeader],
    *,
    ledger: Ledger,
    threshold: float = NEAR_DUPLICATE_NAME_THRESHOLD,
    window_days: int = NEAR_DUPLICATE_WINDOW_DAYS,
) -> SupplierDuplicateReview:
    found = near_duplicate_supplier(current, prior, threshold=threshold, window_days=window_days)
    review = SupplierDuplicateReview(
        decision="HOLD" if found else "CLEAR",
        reason_code="NEAR_DUPLICATE_SUPPLIER" if found else None,
        discrepancies=found,
    )
    ledger.append("supplier_duplicate_review", {
        **review.model_dump(mode="json"),
        "invoice_id": current.invoice_id,
        "related_invoice_ids": [d.expected for d in found],
    })
    return review
