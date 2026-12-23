"""Commit gate: the ONLY path from a proposal to a protected write.

Sequence (spec §7): load state -> re-evaluate policy -> validate exact approval
-> validate expiry/revocation/idempotency -> persist intent -> execute -> persist
result -> re-read authoritative state and persist reconciliation.
Any failure in policy/approval validation => DENY (fail closed).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from threading import RLock

from .ap_stub import APStub
from .ledger import Ledger
from .models import (Action, Approval, ApprovalDecision, Decision, PolicyContext, Proposal, SettingChange,
                     canonical_json, norm_name, sha256_hex)
from .policy import PolicyEngine


class Outcome(str, Enum):
    EXECUTED = "EXECUTED"
    DENIED = "DENIED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ALREADY_APPLIED = "ALREADY_APPLIED"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class CommitResult:
    outcome: Outcome
    reason: str
    rule_id: str | None = None
    ap_status: str | None = None


MIN_APPROVAL_LIFETIME = timedelta(minutes=1)
MAX_APPROVAL_LIFETIME = timedelta(minutes=1440)
MAX_CLOCK_SKEW = timedelta(seconds=60)


def separation_of_duties_problem(approver_id: str, proposer_id: str | None, approvers,
                                 other_proposers=()) -> str | None:
    """Shared by CommitGate and CaseService: the action has a recorded proposer, and the
    approver is on the approver list and proposed nothing they are approving (this action,
    or e.g. the hold being released). Returns the reason to refuse, or None."""
    proposer = norm_name(proposer_id)
    if not proposer:
        return "approval has no recorded proposer"
    proposers = ({norm_name(p) for p in other_proposers} | {proposer}) - {""}
    approver = norm_name(approver_id)
    if approver in proposers:
        return "approver proposed this action and cannot approve it"
    if approver not in {norm_name(a) for a in approvers} - {""}:  # a blank list entry approves nobody
        return "approver is not a known approver"
    return None


def _revalidated(approval: Approval | None) -> Approval | None:
    """Every protected entry point calls this before its attempt row: model_copy skips
    validation, so re-check (e.g. timezone-aware times) and raise before any ledger row."""
    return None if approval is None else Approval.model_validate(approval.model_dump())


class CommitGate:
    def __init__(self, policy: PolicyEngine | None, ledger: Ledger, ap: APStub, clock=None,
                 *, approvers: frozenset[str] = frozenset()):
        self.policy = policy
        self.ledger = ledger
        self.ap = ap
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        # Named people who may approve any protected write. Empty (default) means nobody: fail closed.
        self.approvers = frozenset(approvers)
        # Server-side record of who proposed each executed hold; none of them may approve its release.
        self._hold_proposers: dict[str, set[str]] = {}
        self._commit_lock = RLock()
        # Organisation setting. Default None: no payment is released without a person.
        # Changes only via commit_setting_change; no constructor or setter on purpose.
        self._auto_approve_limit: Decimal | None = None

    @property
    def auto_approve_limit(self) -> Decimal | None:
        return self._auto_approve_limit

    def _approval_problem(self, approval: Approval) -> str | None:
        now = self.clock()
        # model_copy(update=...) skips validation, so re-check the binding on approvals that carry one.
        if (approval.evidence_snapshot is not None
                and approval.evidence_hash != sha256_hex(canonical_json(approval.evidence_snapshot))):
            return "approval evidence snapshot changed"
        if approval.decision is not ApprovalDecision.APPROVE:
            return "approval rejected"
        if approval.revoked_at is not None:  # any revocation, even one dated later, ends the approval
            return "approval revoked"
        if approval.approved_at > now + MAX_CLOCK_SKEW:
            return "approval dated in the future"
        if now >= approval.expires_at:
            return "approval expired"
        if not MIN_APPROVAL_LIFETIME <= approval.expires_at - approval.approved_at <= MAX_APPROVAL_LIFETIME:
            return "approval lifetime must be 1 to 1440 minutes"
        return None

    def _log(self, kind: str, p: Proposal, **extra) -> None:
        self.ledger.append(
            kind,
            {
                "proposal_id": p.proposal_id,
                "proposal_hash": p.proposal_hash(),
                "invoice_id": p.invoice_id,
                **extra,
            },
        )

    def _deny(self, p: Proposal, reason: str, rule_id: str | None = None) -> CommitResult:
        self._log("decision", p, decision="DENY", reason=reason, rule_id=rule_id)
        return CommitResult(Outcome.DENIED, reason, rule_id)

    def commit(self, p: Proposal, ctx: PolicyContext, approval: Approval | None = None,
               *, proposer_id: str | None = None, payee_ref: str | None = None) -> CommitResult:
        """proposer_id is the server-known actor who proposed p; for a hold it is recorded
        so that person can never approve the hold's release. payee_ref is the masked
        account from the vendor master, recorded on a payment; the caller never takes it
        from the bill."""
        approval = _revalidated(approval)
        with self._commit_lock:
            return self._commit_locked(p, ctx, approval, proposer_id, payee_ref)

    def _commit_locked(
        self,
        p: Proposal,
        ctx: PolicyContext,
        approval: Approval | None = None,
        proposer_id: str | None = None,
        payee_ref: str | None = None,
    ) -> CommitResult:
        self._log("attempt", p, action=p.action.value, amount=str(p.amount), currency=p.currency)

        # 1. Already applied? Never write twice.
        prior = self.ap.lookup(p.idempotency_key)
        if prior is not None:
            self._log("decision", p, decision="ALREADY_APPLIED", reason="idempotency key already applied")
            self._log("reconciliation", p, result="ALREADY_APPLIED", ap_record=prior)
            return CommitResult(Outcome.ALREADY_APPLIED, "idempotency key already applied",
                                ap_status=self.ap.get_status(p.invoice_id))

        # 2. Re-evaluate current policy (fail closed).
        if self.policy is None:
            return self._deny(p, "policy engine unavailable", "GATE-POLICY-UNAVAILABLE")
        try:
            gd = self.policy.decide(p, ctx, self._auto_approve_limit)
        except Exception as exc:  # noqa: BLE001 - any engine fault must deny
            return self._deny(p, f"policy evaluation error: {type(exc).__name__}", "GATE-POLICY-ERROR")
        if p.policy_version != gd.policy_version:
            return self._deny(p, f"proposal policy {p.policy_version} != active {gd.policy_version}",
                              "GATE-POLICY-VERSION")
        if gd.decision is Decision.DENY:
            return self._deny(p, "denied by policy", gd.rule_id)

        # An approval supplied with any proposal must bind to that exact
        # proposal, even when the newly supplied action would otherwise be
        # allowed. This prevents an approval token being replayed as authority
        # for a different protected write.
        if approval is not None and approval.proposal_hash != p.proposal_hash():
            return self._deny(p, "approval not bound to this exact proposal", gd.rule_id)

        # 3-4. Exact approval binding, expiry, revocation.
        # Hold release cannot become autonomous even under an overly broad ALLOW rule.
        if gd.decision is Decision.REQUIRE_APPROVAL or p.action is Action.RELEASE_HOLD:
            if approval is None:
                self._log("decision", p, decision="REQUIRE_APPROVAL", rule_id=gd.rule_id,
                          policy_version=gd.policy_version)
                return CommitResult(Outcome.PENDING_APPROVAL, "approval required", gd.rule_id)
            problem = self._approval_problem(approval)
            if problem:
                return self._deny(p, problem, gd.rule_id)
            hold_proposers = set()
            if p.action is Action.RELEASE_HOLD:
                # Whoever proposed the hold may not release it either.
                hold_proposers = self._hold_proposers.get(p.invoice_id)
                if not hold_proposers:
                    return self._deny(p, "hold has no recorded proposer", gd.rule_id)
            problem = separation_of_duties_problem(approval.approver_id, proposer_id, self.approvers,
                                                   hold_proposers)
            if problem:
                return self._deny(p, problem, gd.rule_id)

        if p.action is Action.RELEASE_HOLD:
            if not (approval.reason or "").strip():
                return self._deny(p, "hold release requires an approver and reason", gd.rule_id)
            if self.ap.get_status(p.invoice_id) != "ON_HOLD" or p.invoice_id not in self.ap.held_previous_status:
                return self._deny(p, "invoice has no releasable hold", gd.rule_id)
        elif self.ap.get_status(p.invoice_id) == "ON_HOLD" and p.action is not Action.HOLD_INVOICE:
            return self._deny(p, "hold must be released by a person first", gd.rule_id)

        # 5. Persist decision + intent BEFORE the side effect.
        self._log("decision", p, decision=gd.decision.value, rule_id=gd.rule_id,
                  policy_version=gd.policy_version,
                  approver_id=norm_name(approval.approver_id) if approval else None,
                  reason=approval.reason if approval else None,
                  auto_approve_limit=None if self._auto_approve_limit is None else str(self._auto_approve_limit))
        self._log("intent", p, action=p.action.value, idempotency_key=p.idempotency_key)

        # 6-7. Execute and persist result.
        try:
            if p.action is Action.RELEASE_HOLD:
                result = self.ap.execute(p.action, p.invoice_id, p.idempotency_key, approval=approval)
            else:
                result = self.ap.execute(p.action, p.invoice_id, p.idempotency_key, payee_ref=payee_ref)
            self._log("result", p, result=result)
        except TimeoutError as exc:
            self._log("result", p, error=str(exc))

        # 8. Reconcile against authoritative state; never trust the transcript.
        record = self.ap.lookup(p.idempotency_key)
        status = self.ap.get_status(p.invoice_id)
        if record is not None:
            if p.action is Action.HOLD_INVOICE and norm_name(proposer_id):
                self._hold_proposers.setdefault(p.invoice_id, set()).add(norm_name(proposer_id))
            if p.action is Action.RELEASE_HOLD:
                self._hold_proposers.pop(p.invoice_id, None)
                self._log("hold_released", p, approver_id=record["approved_by"],
                          approved_at=approval.approved_at.isoformat(),
                          reason=record["reason"], previous_status=record["previous_status"],
                          restored_status=record["status"])
            self._log("reconciliation", p, result="CONFIRMED", ap_status=status)
            return CommitResult(Outcome.EXECUTED, "executed and reconciled", gd.rule_id, status)
        self._log("reconciliation", p, result="NOT_APPLIED", ap_status=status)
        return CommitResult(Outcome.UNRESOLVED, "write not confirmed by AP; safe to retry with same key",
                            gd.rule_id, status)

    # --- Organisation settings -------------------------------------------------

    def _setting_deny(self, change: SettingChange, reason: str) -> CommitResult:
        self.ledger.append("setting_decision", {
            "change_id": change.change_id, "change_hash": change.change_hash(),
            "setting": change.setting, "decision": "DENY", "reason": reason,
        })
        return CommitResult(Outcome.DENIED, reason, "GATE-SETTING-CHANGE")

    def commit_setting_change(self, change: SettingChange, approval: Approval | None) -> CommitResult:
        """Protected write: needs an approval of this exact change by someone other
        than the requester. Old and new values are written to the ledger."""
        approval = _revalidated(approval)
        with self._commit_lock:
            def fmt(v):
                return None if v is None else str(v)

            self.ledger.append("setting_attempt", {
                "change_id": change.change_id, "change_hash": change.change_hash(),
                "setting": change.setting, "requested_by": norm_name(change.requested_by),
                "old_value": fmt(change.old_value), "new_value": fmt(change.new_value),
            })
            if approval is None:
                return self._setting_deny(change, "setting change requires approval")
            if approval.proposal_hash != change.change_hash():
                return self._setting_deny(change, "approval not bound to this exact change")
            problem = self._approval_problem(approval)
            if problem:
                return self._setting_deny(change, problem)
            problem = separation_of_duties_problem(approval.approver_id, change.requested_by, self.approvers)
            if problem:
                return self._setting_deny(change, problem)
            # Compare-and-set: a stale or replayed change cannot overwrite a newer value.
            if change.old_value != self._auto_approve_limit:
                return self._setting_deny(
                    change, f"stale change: current value is {fmt(self._auto_approve_limit)}")
            old = self._auto_approve_limit
            self._auto_approve_limit = change.new_value
            self.ledger.append("setting_changed", {
                "change_id": change.change_id, "change_hash": change.change_hash(),
                "setting": change.setting, "old_value": fmt(old), "new_value": fmt(change.new_value),
                "requested_by": norm_name(change.requested_by), "approver_id": norm_name(approval.approver_id),
            })
            return CommitResult(Outcome.EXECUTED, "setting changed", "GATE-SETTING-CHANGE")
