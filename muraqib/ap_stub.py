"""Synthetic accounts-payable stub. NOT an ERP or payment integration.

Idempotent by key and exposes authoritative state for reconciliation.
Fault injection lets tests simulate timeouts before or after the write.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Action, Approval, ApprovalDecision, norm_name

_STATUS = {
    Action.HOLD_INVOICE: "ON_HOLD",
    Action.REQUEST_CREDIT_NOTE: "CREDIT_NOTE_REQUESTED",
    Action.APPROVE_FOR_PAYMENT: "APPROVED_FOR_PAYMENT",
}


@dataclass
class APStub:
    status: dict[str, str] = field(default_factory=dict)
    applied: dict[str, dict] = field(default_factory=dict)   # idempotency_key -> record
    write_count: int = 0
    fail_before_write: bool = False
    fail_after_write: bool = False
    held_previous_status: dict[str, str | None] = field(default_factory=dict)

    def execute(self, action: Action, invoice_id: str, idempotency_key: str,
                *, approval: Approval | None = None, payee_ref: str | None = None) -> dict:
        if idempotency_key in self.applied:
            return {**self.applied[idempotency_key], "replayed": True}
        if self.fail_before_write:
            raise TimeoutError("AP stub timeout (before write)")
        before = self.get_status(invoice_id)
        if action is Action.RELEASE_HOLD:
            if (approval is None or approval.decision is not ApprovalDecision.APPROVE
                    or not approval.approver_id.strip() or not (approval.reason or "").strip()):
                raise PermissionError("hold release requires a human approval and reason")
            if before != "ON_HOLD" or invoice_id not in self.held_previous_status:
                raise ValueError("invoice has no releasable hold")
            after = self.held_previous_status.pop(invoice_id)
        else:
            if before == "ON_HOLD" and action is not Action.HOLD_INVOICE:
                raise ValueError("release the hold with human approval before another action")
            if action is Action.HOLD_INVOICE and before != "ON_HOLD":
                self.held_previous_status[invoice_id] = before
            after = _STATUS[action]
        record = {"invoice_id": invoice_id, "action": action.value, "status": after}
        if action is Action.APPROVE_FOR_PAYMENT and payee_ref is not None:
            record["payee_ref"] = payee_ref  # masked vendor-master account; never from the bill
        if action is Action.RELEASE_HOLD:
            record.update(previous_status=before, approved_by=norm_name(approval.approver_id),
                          reason=approval.reason)
        if after is None:
            self.status.pop(invoice_id, None)
        else:
            self.status[invoice_id] = after
        self.applied[idempotency_key] = record
        self.write_count += 1
        if self.fail_after_write:
            raise TimeoutError("AP stub timeout (after write)")
        return {**record, "replayed": False}

    # Authoritative read for reconciliation.
    def lookup(self, idempotency_key: str) -> dict | None:
        return self.applied.get(idempotency_key)

    def get_status(self, invoice_id: str) -> str | None:
        return self.status.get(invoice_id)
