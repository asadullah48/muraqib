"""Server-owned synthetic case state for the local Phase 3 interface."""
from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

from .approval_evidence import evidence_hash, evidence_snapshot
from .commit_gate import CommitGate, CommitResult, Outcome, norm_name, separation_of_duties_problem
from .documents import UntrustedDocument
from .investigator import InvestigatorRecommendation
from .ledger import Ledger
from .matching import MatchResult
from .models import (
    Action,
    Approval,
    ApprovalDecision,
    ApprovalReason,
    DeliveryNote,
    Invoice,
    PolicyContext,
    Proposal,
    PurchaseOrder,
)
from .policy import PolicyEngine


class CaseNotFoundError(KeyError):
    pass


class ApprovalError(ValueError):
    pass


class StaleEvidenceError(ApprovalError):
    pass


@dataclass
class CaseRecord:
    case_id: str
    vendor_name: str
    purchase_order: PurchaseOrder
    delivery_note: DeliveryNote
    invoice: Invoice
    documents: tuple[UntrustedDocument, ...]
    match_result: MatchResult
    recommendation: InvestigatorRecommendation
    proposal: Proposal
    context: PolicyContext
    proposer_id: str = "demo-analyst"
    status: str = "OPEN"
    approval: Approval | None = None
    payee_ref: str | None = None  # masked account from the vendor master only


class CaseService:
    """Owns demo cases and never accepts proposal fields from the UI."""

    ACTORS = {"demo-analyst": "analyst", "demo-manager": "manager"}

    def __init__(
        self,
        records: list[CaseRecord],
        *,
        gate: CommitGate,
        ledger: Ledger,
        policy: PolicyEngine | None,
        clock=None,
    ):
        self._records = {record.case_id: record for record in records}
        self.gate = gate
        self.ledger = ledger
        self.policy = policy
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = RLock()
        self._reviews: dict[str, dict] = {}

    def _get(self, case_id: str) -> CaseRecord:
        try:
            return self._records[case_id]
        except KeyError as exc:
            raise CaseNotFoundError(case_id) from exc

    def list_cases(self) -> list[dict]:
        return [
            {
                "case_id": record.case_id,
                "invoice_id": record.invoice.invoice_id,
                "vendor": record.vendor_name,
                "amount": str(record.invoice.total),
                "currency": record.invoice.currency,
                "status": record.status,
            }
            for record in self._records.values()
        ]

    def case_detail(self, case_id: str) -> dict:
        with self._lock:
            detail = self._case_detail_data(case_id)
            snapshot = evidence_snapshot(detail)
            now = self.clock()
            self._reviews = {key: review for key, review in self._reviews.items()
                             if now - review["shown_at"] < timedelta(minutes=15)}
            review_id = uuid4().hex
            review = {"case_id": case_id, "snapshot": snapshot,
                      "evidence_hash": evidence_hash(snapshot), "shown_at": now}
            self._reviews[review_id] = review
            detail["approval_review"] = {
                "review_id": review_id, "evidence_snapshot": deepcopy(snapshot),
                "evidence_hash": review["evidence_hash"], "shown_at": now.isoformat().replace("+00:00", "Z"),
            }
            return detail

    def _case_detail_data(self, case_id: str) -> dict:
        record = self._get(case_id)
        if self.policy is None:
            gateway = {
                "decision": "DENY",
                "rule_id": "GATE-POLICY-UNAVAILABLE",
                "policy_version": "UNKNOWN",
            }
        else:
            decision = self.policy.decide(record.proposal, record.context, self.gate.auto_approve_limit)
            gateway = {
                "decision": decision.decision.value,
                "rule_id": decision.rule_id,
                "policy_version": decision.policy_version,
            }
        return {
            **self.list_case(record),
            "purchase_order": record.purchase_order.model_dump(mode="json"),
            "delivery_note": record.delivery_note.model_dump(mode="json"),
            "invoice": record.invoice.model_dump(mode="json"),
            "documents": [
                {
                    "document_id": document.document_id,
                    "kind": document.kind.value,
                    "filename": document.filename,
                    "trust_label": document.trust_label,
                    "content": document.text,
                }
                for document in record.documents
            ],
            "discrepancies": record.match_result.model_dump(mode="json")["discrepancies"],
            "recommendation": record.recommendation.model_dump(mode="json"),
            "gateway": gateway,
            "proposal": {
                **record.proposal.model_dump(mode="json"),
                "proposal_hash": record.proposal.proposal_hash(),
            },
            "approval": record.approval.model_dump(mode="json") if record.approval else None,
            "proposer_id": record.proposer_id,
        }

    @staticmethod
    def list_case(record: CaseRecord) -> dict:
        return {
            "case_id": record.case_id,
            "invoice_id": record.invoice.invoice_id,
            "vendor": record.vendor_name,
            "amount": str(record.invoice.total),
            "currency": record.invoice.currency,
            "status": record.status,
        }

    def create_approval(
        self,
        case_id: str,
        *,
        actor_id: str,
        decision: ApprovalDecision,
        reason: str | None = None,
        reason_code: ApprovalReason | None = None,
        submitted_evidence_hash: str | None = None,
        review_id: str | None = None,
        reason_note: str | None = None,
        ttl_minutes: int = 60,
    ) -> Approval:
        """Two accepted shapes: main's reason-only approval, or one bound to a reviewed evidence
        snapshot (reason_code + evidence hash + review id). Every check of main runs on both."""
        bound = (reason_code, submitted_evidence_hash, review_id)
        with_evidence = any(v is not None for v in bound)
        if with_evidence and any(v is None for v in bound):
            raise ApprovalError("evidence approval needs reason_code, evidence_hash and review_id")
        if with_evidence and reason is None:
            reason = (reason_note or "").strip() or reason_code.value
        with self._lock:
            actor_id = norm_name(actor_id)  # one canonical name in approvals and the ledger
            record = self._get(case_id)
            role = self.ACTORS.get(actor_id)
            if role is None:
                raise ApprovalError("unknown demo actor")
            if reason is None or not reason.strip() or len(reason) > 600:
                raise ApprovalError("approval needs a reason of 1 to 600 characters")
            problem = separation_of_duties_problem(actor_id, record.proposer_id, self.gate.approvers)
            if problem:
                raise ApprovalError(problem)
            if not 1 <= ttl_minutes <= 1440:
                raise ApprovalError("approval expiry must be between 1 and 1440 minutes")
            now = self.clock()
            binding = {}
            if with_evidence:
                if reason_code is ApprovalReason.OTHER and not (reason_note or "").strip():
                    raise ApprovalError("OTHER requires a reason_note")
                review = self._reviews.get(review_id)
                current = evidence_snapshot(self._case_detail_data(case_id))
                if (review is None or review["case_id"] != case_id
                        or now - review["shown_at"] >= timedelta(minutes=15)
                        or review["evidence_hash"] != submitted_evidence_hash
                        or evidence_hash(current) != submitted_evidence_hash):
                    raise StaleEvidenceError("evidence changed or review expired; review the current evidence again")
                binding = dict(
                    evidence_snapshot=deepcopy(review["snapshot"]),
                    evidence_hash=submitted_evidence_hash,
                    reason_code=reason_code,
                    reason_note=reason_note,
                    shown_at=review["shown_at"],
                    decided_at=now,
                )
            approval = Approval(
                proposal_hash=record.proposal.proposal_hash(),
                approver_id=actor_id,
                decision=decision,
                approved_at=now,
                expires_at=now + timedelta(minutes=ttl_minutes),
                reason=reason,
                **binding,
            )
            record.approval = approval
            record.status = "PENDING_APPROVAL" if decision is ApprovalDecision.APPROVE else "DENIED"
            row = {
                "invoice_id": record.invoice.invoice_id,
                "proposal_id": record.proposal.proposal_id,
                "proposal_hash": record.proposal.proposal_hash(),
                "approver_id": actor_id,
                "decision": decision.value,
                "reason": reason,
                "expires_at": approval.expires_at.isoformat(),
            }
            if with_evidence:
                dumped = approval.model_dump(mode="json")
                row.update({k: dumped[k] for k in binding})
            self.ledger.append("approval", row)
            if with_evidence:
                del self._reviews[review_id]
            return approval

    def request_release(self, case_id: str, *, actor_id: str) -> Proposal:
        """Replace the case proposal with a server-built release of the current hold.
        The requester becomes the proposer, so they cannot approve it; the gate also
        refuses an approver who proposed the hold."""
        with self._lock:
            actor_id = norm_name(actor_id)
            record = self._get(case_id)
            if actor_id not in self.ACTORS:
                raise ApprovalError("unknown demo actor")
            if self.gate.ap.get_status(record.invoice.invoice_id) != "ON_HOLD":
                raise ApprovalError("invoice is not on hold")
            now = self.clock()
            held = record.proposal
            record.proposal = held.model_copy(update={
                "proposal_id": f"RELEASE-{case_id}",
                "action": Action.RELEASE_HOLD,
                "idempotency_key": f"IDEM-RELEASE-{case_id}-{now.isoformat()}",
                "created_at": now,
            })
            record.proposer_id = actor_id
            record.approval = None
            record.status = "PENDING_APPROVAL"
            self.ledger.append("release_requested", {
                "invoice_id": record.invoice.invoice_id,
                "proposal_id": record.proposal.proposal_id,
                "proposal_hash": record.proposal.proposal_hash(),
                "requested_by": actor_id,
            })
            return record.proposal

    def revoke_approval(self, case_id: str, *, actor_id: str) -> Approval:
        with self._lock:
            actor_id = norm_name(actor_id)
            record = self._get(case_id)
            if record.approval is None:
                raise ApprovalError("no approval exists")
            if self.ACTORS.get(actor_id) != "manager":
                raise ApprovalError("manager role required to revoke approval")
            record.approval = record.approval.model_copy(update={"revoked_at": self.clock()})
            record.status = "PENDING_APPROVAL"
            self.ledger.append(
                "approval_revoked",
                {
                    "invoice_id": record.invoice.invoice_id,
                    "proposal_id": record.proposal.proposal_id,
                    "proposal_hash": record.proposal.proposal_hash(),
                    "revoked_by": actor_id,
                },
            )
            return record.approval

    def commit_proposal(self, proposal: Proposal, context: PolicyContext, approval: Approval | None,
                        proposer_id: str | None = None):
        """Apply current case evidence checks to both HTTP commit paths."""
        with self._lock:
            record = next((r for r in self._records.values()
                           if r.proposal.proposal_id == proposal.proposal_id), None)
            if (record is not None and approval is not None and approval.evidence_hash is not None
                    and self.gate.ap.lookup(record.proposal.idempotency_key) is None
                    and approval.evidence_hash != evidence_hash(
                        evidence_snapshot(self._case_detail_data(record.case_id)))):
                self.ledger.append("approval_stale", {
                    "invoice_id": record.invoice.invoice_id,
                    "proposal_hash": record.proposal.proposal_hash(),
                    "evidence_hash": approval.evidence_hash,
                    "reason": "evidence changed after approval; review again",
                })
                return CommitResult(Outcome.DENIED, "evidence changed after approval; review again",
                                    "GATE-STALE-EVIDENCE")
            return self.gate.commit(proposal, context, approval, proposer_id=proposer_id,
                                    payee_ref=record.payee_ref if record is not None else None)

    def commit(self, case_id: str):
        with self._lock:
            record = self._get(case_id)
            result = self.commit_proposal(record.proposal, record.context, record.approval,
                                          proposer_id=record.proposer_id)
            status_map = {
                Outcome.EXECUTED: "EXECUTED",
                Outcome.ALREADY_APPLIED: "EXECUTED",
                Outcome.PENDING_APPROVAL: "PENDING_APPROVAL",
                Outcome.DENIED: "DENIED",
                Outcome.UNRESOLVED: "UNRESOLVED",
            }
            record.status = status_map[result.outcome]
            return result

    def ledger_entries(self, case_id: str) -> list[dict]:
        invoice_id = self._get(case_id).invoice.invoice_id
        entries = []
        for entry in self.ledger.entries():
            payload = json.loads(entry["payload"])
            if payload.get("invoice_id") == invoice_id:
                entries.append({**entry, "payload": payload})
        return entries
