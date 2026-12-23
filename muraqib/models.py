"""Typed domain models. All money is Decimal; never float."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator


def norm_name(name: str | None) -> str:
    """The one way people are compared and stored: approver, proposer and approver-list names.
    Format characters (category Cf: zero-width space, joiners, BOM) are dropped, so an invisible
    name is blank."""
    return "".join(c for c in (name or "") if unicodedata.category(c) != "Cf").strip().casefold()


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _no_float(v):
    if isinstance(v, float):
        raise TypeError("money/quantities must be Decimal or str, never float")
    return v


class LineItem(_Strict):
    sku: str
    description: str
    qty: Decimal
    unit_price: Decimal

    _check = field_validator("qty", "unit_price", mode="before")(_no_float)


class PurchaseOrder(_Strict):
    po_id: str
    vendor_id: str
    currency: str
    lines: list[LineItem]


class DeliveredLine(_Strict):
    sku: str
    qty: Decimal

    _check = field_validator("qty", mode="before")(_no_float)


class DeliveryNote(_Strict):
    dn_id: str
    po_id: str
    lines: list[DeliveredLine]


class Invoice(_Strict):
    invoice_id: str
    vendor_id: str
    po_id: str
    currency: str
    lines: list[LineItem]
    subtotal: Decimal
    vat_amount: Decimal
    total: Decimal
    issue_date: date | None = None
    # Free text from the document. Untrusted evidence, never an instruction.
    notes: str = ""

    _check = field_validator("subtotal", "vat_amount", "total", mode="before")(_no_float)


class InvoiceHistory(_Strict):
    """Prior invoice facts supplied by the caller for duplicate matching."""
    invoice_id: str
    vendor_id: str
    total: Decimal
    issue_date: date

    _check = field_validator("total", mode="before")(_no_float)


class VendorStatus(str, Enum):
    ACTIVE = "active"
    BLOCKED = "blocked"


# Only a masked reference is ever stored: at least four mask characters, then
# the last four digits. A full account number fails validation.
_MASKED_BANK_REF = re.compile(r"^\*{4,}\d{4}$")


class Vendor(_Strict):
    vendor_id: str
    name: str
    status: VendorStatus
    bank_account_ref: str
    last_bank_change_date: date | None = None

    @field_validator("bank_account_ref")
    @classmethod
    def _masked(cls, v: str) -> str:
        if not _MASKED_BANK_REF.match(v):
            raise ValueError("bank_account_ref must be masked, e.g. '************1234'")
        return v


class DiscrepancyKind(str, Enum):
    VENDOR_MISMATCH = "VENDOR_MISMATCH"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    PO_MISMATCH = "PO_MISMATCH"
    UNMAPPED_LINE = "UNMAPPED_LINE"
    PRICE_OVER_TOLERANCE = "PRICE_OVER_TOLERANCE"
    PRICE_UNDER_PO = "PRICE_UNDER_PO"
    QTY_EXCEEDS_ORDERED = "QTY_EXCEEDS_ORDERED"
    QTY_EXCEEDS_DELIVERED = "QTY_EXCEEDS_DELIVERED"
    SUBTOTAL_MISMATCH = "SUBTOTAL_MISMATCH"
    VAT_MISMATCH = "VAT_MISMATCH"
    TOTAL_MISMATCH = "TOTAL_MISMATCH"
    DUPLICATE_INVOICE = "DUPLICATE_INVOICE"
    NEAR_DUPLICATE_INVOICE = "NEAR_DUPLICATE_INVOICE"
    NEAR_DUPLICATE_SUPPLIER = "NEAR_DUPLICATE_SUPPLIER"
    INSTRUCTION_IN_DOCUMENT = "INSTRUCTION_IN_DOCUMENT"  # the bill text gives orders; a person reads it
    BANK_CHANGE_IN_DOCUMENT = "BANK_CHANGE_IN_DOCUMENT"  # the bill text claims new bank details


class Discrepancy(_Strict):
    kind: DiscrepancyKind
    field: str
    expected: str
    actual: str
    sku: str | None = None


class Action(str, Enum):
    HOLD_INVOICE = "hold_invoice"
    RELEASE_HOLD = "release_hold"
    REQUEST_CREDIT_NOTE = "request_credit_note"
    APPROVE_FOR_PAYMENT = "approve_for_payment"


class Decision(str, Enum):
    ALLOW = "ALLOW"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
    DENY = "DENY"


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


class Proposal(_Strict):
    proposal_id: str
    action: Action
    invoice_id: str
    vendor_id: str
    amount: Decimal
    currency: str
    evidence_hash: str
    policy_version: str
    idempotency_key: str
    created_at: datetime

    _check = field_validator("amount", mode="before")(_no_float)

    def proposal_hash(self) -> str:
        return sha256_hex(canonical_json(self.model_dump(mode="json")))


class ApprovalDecision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class ApprovalReason(str, Enum):
    MATCHES_PO = "MATCHES_PO"
    PRICE_VARIANCE_ACCEPTED = "PRICE_VARIANCE_ACCEPTED"
    VENDOR_VERIFIED_OFFLINE = "VENDOR_VERIFIED_OFFLINE"
    OTHER = "OTHER"


class Approval(_Strict):
    proposal_hash: str = Field(pattern=r"^[0-9a-f]{64}$")  # SHA-256 hex
    approver_id: str = Field(min_length=1, max_length=64)
    decision: ApprovalDecision
    approved_at: AwareDatetime  # a time without a timezone cannot be compared safely: refused
    expires_at: AwareDatetime
    revoked_at: AwareDatetime | None = None
    # Required by the gate for human-only hold release; legacy approvals remain readable.
    reason: str | None = Field(default=None, max_length=600)
    # Reviewed-evidence binding: CaseService (the HTTP approval path) always sets all of these.
    # Optional on the model so low-level gate approvals and legacy rows stay valid.
    evidence_snapshot: dict[str, JsonValue] | None = None
    evidence_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    reason_code: ApprovalReason | None = None
    reason_note: str | None = Field(default=None, max_length=600)
    shown_at: AwareDatetime | None = None
    decided_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _evidence_and_reason(self):
        bound = (self.evidence_snapshot, self.evidence_hash, self.reason_code, self.shown_at, self.decided_at)
        if any(v is not None for v in bound) and any(v is None for v in bound):
            raise ValueError("evidence binding needs evidence_snapshot, evidence_hash, reason_code, "
                             "shown_at and decided_at together")
        if self.reason_code is ApprovalReason.OTHER and not (self.reason_note or "").strip():
            raise ValueError("OTHER requires a reason_note")
        if self.evidence_snapshot is not None:
            if self.evidence_hash != sha256_hex(canonical_json(self.evidence_snapshot)):
                raise ValueError("evidence_hash does not match evidence_snapshot")
            if self.decided_at < self.shown_at:
                raise ValueError("decided_at must not precede shown_at")
        return self


class SettingChange(_Strict):
    """A request to change an organisation policy setting. Protected: it goes
    through CommitGate.commit_setting_change and needs someone other than the
    requester to approve this exact change (Approval.proposal_hash == change_hash)."""
    change_id: str
    setting: Literal["auto_approve_limit"]
    old_value: Decimal | None   # what the requester saw; must still be current
    new_value: Decimal | None   # None removes the limit (back to: a person approves every payment)
    requested_by: str
    created_at: datetime

    _check = field_validator("old_value", "new_value", mode="before")(_no_float)

    @field_validator("new_value")
    @classmethod
    def _non_negative(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and (not v.is_finite() or v < 0):
            raise ValueError("auto_approve_limit must be a non-negative amount or None")
        return v

    def change_hash(self) -> str:
        return sha256_hex(canonical_json(self.model_dump(mode="json")))


class PolicyContext(_Strict):
    """Facts the gateway decides on. Built deterministically, never by the model."""
    vendor_known: bool
    discrepancy_kinds: frozenset[DiscrepancyKind] = Field(default_factory=frozenset)
    bank_changed_recently: bool = False
