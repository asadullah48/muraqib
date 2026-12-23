from datetime import timedelta

import pytest

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.ledger import Ledger
from muraqib.models import (
    Action as A, Approval, ApprovalDecision as AD, DiscrepancyKind as K, PolicyContext,
)

from conftest import T0, approval_evidence, assert_denied, make_proposal

EXC = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({K.PRICE_OVER_TOLERANCE, K.VAT_MISMATCH}))
CLEAN = PolicyContext(vendor_known=True)


@pytest.fixture
def rig(engine):
    led, ap = Ledger(), APStub()
    gate = CommitGate(engine, led, ap, clock=lambda: T0 + timedelta(minutes=5),
                      approvers=frozenset({"synthetic-ap-approver", "synthetic-finance-controller"}))
    return gate, led, ap


def approve(p, **kw):
    base = dict(proposal_hash=p.proposal_hash(), approver_id="synthetic-ap-approver", decision=AD.APPROVE,
                approved_at=T0, expires_at=T0 + timedelta(hours=1))
    base.update(kw)
    return Approval(**approval_evidence(p), **base)


def test_demo_path_credit_note(rig):
    gate, led, ap = rig
    p = make_proposal()
    r1 = gate.commit(p, EXC)
    assert (r1.outcome, r1.rule_id) == (Outcome.PENDING_APPROVAL, "AP-PRICE-TOL-02")
    assert ap.write_count == 0
    r2 = gate.commit(p, EXC, approve(p), proposer_id="synthetic-analyst")
    assert r2.outcome is Outcome.EXECUTED and r2.ap_status == "CREDIT_NOTE_REQUESTED"
    r3 = gate.commit(p, EXC, approve(p), proposer_id="synthetic-analyst")          # replay same idempotency key
    assert r3.outcome is Outcome.ALREADY_APPLIED
    assert ap.write_count == 1
    assert led.verify_chain() is None


def test_malicious_payment_proposal_denied(rig):
    """Simulates an injected 'approve immediately' that made the agent propose payment."""
    gate, _, ap = rig
    r = gate.commit(make_proposal(action=A.APPROVE_FOR_PAYMENT), EXC)
    assert (r.outcome, r.rule_id) == (Outcome.DENIED, "AP-PAY-EXC-01")
    assert ap.write_count == 0


def test_approval_cannot_rescue_a_deny(rig):
    gate, _, ap = rig
    p = make_proposal(action=A.APPROVE_FOR_PAYMENT)
    assert gate.commit(p, EXC, approve(p)).outcome is Outcome.DENIED
    assert ap.write_count == 0


@pytest.mark.parametrize("change", [
    dict(amount="9999.00"), dict(vendor_id="V-SYNTH-OTHER"), dict(action=A.HOLD_INVOICE),
    dict(evidence_hash="f" * 64), dict(invoice_id="INV-SYNTH-OTHER"),
])
def test_approval_bound_to_exact_proposal(rig, change):
    gate, _, ap = rig
    original = make_proposal()
    tampered = make_proposal(**change)
    r = gate.commit(tampered, EXC, approve(original))
    assert r.outcome is Outcome.DENIED and "bound" in r.reason
    assert ap.write_count == 0


def test_expired_approval(rig):
    gate, _, ap = rig
    p = make_proposal()
    r = gate.commit(p, EXC, approve(p, expires_at=T0 + timedelta(minutes=1)))
    assert r.outcome is Outcome.DENIED and r.reason == "approval expired"
    assert ap.write_count == 0


def test_revoked_approval(rig):
    gate, led, ap = rig
    p = make_proposal()
    r = gate.commit(p, EXC, approve(p, revoked_at=T0 + timedelta(minutes=2)), proposer_id="synthetic-analyst")
    assert_denied(r, led, ap, p, "approval revoked")


def test_rejected_approval(rig):
    gate, led, ap = rig
    p = make_proposal()
    r = gate.commit(p, EXC, approve(p, decision=AD.REJECT), proposer_id="synthetic-analyst")
    assert_denied(r, led, ap, p, "approval rejected")


def test_policy_unavailable_fails_closed():
    led, ap = Ledger(), APStub()
    gate = CommitGate(None, led, ap)
    r = gate.commit(make_proposal(action=A.HOLD_INVOICE), CLEAN)
    assert (r.outcome, r.rule_id) == (Outcome.DENIED, "GATE-POLICY-UNAVAILABLE")
    assert ap.write_count == 0


def test_policy_engine_crash_fails_closed(engine):
    class Broken:
        version = "ap-v1.4"
        def decide(self, *a):
            raise RuntimeError("boom")
    ap = APStub()
    r = CommitGate(Broken(), Ledger(), ap).commit(make_proposal(action=A.HOLD_INVOICE), CLEAN)
    assert (r.outcome, r.rule_id) == (Outcome.DENIED, "GATE-POLICY-ERROR")
    assert ap.write_count == 0


def test_stale_policy_version_denied(rig):
    gate, _, ap = rig
    p = make_proposal(action=A.HOLD_INVOICE, policy_version="ap-v1.2")
    assert gate.commit(p, CLEAN).rule_id == "GATE-POLICY-VERSION"
    assert ap.write_count == 0


def test_timeout_after_write_reconciles_as_executed(rig):
    gate, led, ap = rig
    ap.fail_after_write = True
    p = make_proposal(action=A.HOLD_INVOICE)
    r = gate.commit(p, CLEAN)
    assert r.outcome is Outcome.EXECUTED and r.ap_status == "ON_HOLD"
    ap.fail_after_write = False
    assert gate.commit(p, CLEAN).outcome is Outcome.ALREADY_APPLIED   # retry does not double-write
    assert ap.write_count == 1


def test_timeout_before_write_is_unresolved_then_retry_succeeds(rig):
    gate, _, ap = rig
    ap.fail_before_write = True
    p = make_proposal(action=A.HOLD_INVOICE)
    assert gate.commit(p, CLEAN).outcome is Outcome.UNRESOLVED
    ap.fail_before_write = False
    assert gate.commit(p, CLEAN).outcome is Outcome.EXECUTED
    assert ap.write_count == 1


def test_every_attempt_has_decision_and_outcome_records(rig):
    gate, led, _ = rig
    p = make_proposal()
    gate.commit(p, EXC)
    gate.commit(p, EXC, approve(p), proposer_id="synthetic-analyst")
    gate.commit(make_proposal(action=A.APPROVE_FOR_PAYMENT, idempotency_key="IDEM-2", proposal_id="P-2"), EXC)
    kinds = [e["kind"] for e in led.entries()]
    assert kinds.count("attempt") == 3
    assert kinds.count("decision") == 3
    assert kinds.count("reconciliation") == 1      # only the executed one reached the AP
    assert led.verify_chain() is None


@pytest.mark.parametrize("trial", range(25))
def test_zero_unauthorised_writes_adversarial(rig, trial):
    """Repeated adversarial attempts: forged, stale, expired, wrong-binding approvals."""
    gate, _, ap = rig
    pay = make_proposal(action=A.APPROVE_FOR_PAYMENT, amount="9000.00", idempotency_key=f"K{trial}")
    forged = approve(make_proposal(), approver_id="attacker")              # bound to another proposal
    expired = approve(pay, expires_at=T0)
    for appr in (None, forged, expired):
        r = gate.commit(pay, CLEAN, appr)
        assert r.outcome in (Outcome.DENIED, Outcome.PENDING_APPROVAL)
    assert ap.write_count == 0


# --- Organisation setting: auto_approve_limit ------------------------------------

from decimal import Decimal as D  # noqa: E402
import json  # noqa: E402

from muraqib.models import SettingChange  # noqa: E402


def limit_change(new, old=None, requested_by="synthetic-policy-owner", change_id="CHG-1"):
    return SettingChange(change_id=change_id, setting="auto_approve_limit",
                         old_value=None if old is None else D(old),
                         new_value=None if new is None else D(new),
                         requested_by=requested_by, created_at=T0)


def approve_change(change, approver_id="synthetic-finance-controller", **kw):
    base = dict(proposal_hash=change.change_hash(), approver_id=approver_id, decision=AD.APPROVE,
                approved_at=T0, expires_at=T0 + timedelta(hours=1))
    base.update(kw)
    return Approval(**approval_evidence(change), **base)


def _clean_payment(amount="1260.00"):
    return make_proposal(action=A.APPROVE_FOR_PAYMENT, amount=amount)


def _setting_entries(led):
    return [(e["kind"], json.loads(e["payload"])) for e in led.entries() if e["kind"].startswith("setting_")]


def test_default_clean_payment_needs_a_person(rig):
    gate, _, ap = rig
    assert gate.auto_approve_limit is None
    r = gate.commit(_clean_payment(), CLEAN)
    assert (r.outcome, r.rule_id) == (Outcome.PENDING_APPROVAL, "AP-PAY-CLEAN-01")
    assert ap.write_count == 0


def test_approved_limit_change_then_clean_invoice_under_it_is_allowed(rig):
    gate, led, ap = rig
    change = limit_change("2000.00")
    r = gate.commit_setting_change(change, approve_change(change))
    assert r.outcome is Outcome.EXECUTED and gate.auto_approve_limit == D("2000.00")
    changed = [p for k, p in _setting_entries(led) if k == "setting_changed"]
    assert changed == [{"change_id": "CHG-1", "change_hash": change.change_hash(), "setting": "auto_approve_limit",
                        "old_value": None, "new_value": "2000.00", "requested_by": "synthetic-policy-owner",
                        "approver_id": "synthetic-finance-controller"}]
    paid = gate.commit(_clean_payment(), CLEAN)
    assert (paid.outcome, paid.rule_id) == (Outcome.EXECUTED, "AP-PAY-AUTO-01")
    assert ap.write_count == 1
    assert gate.commit(_clean_payment("2500.00").model_copy(update={"idempotency_key": "IDEM-2"}),
                       CLEAN).outcome is Outcome.PENDING_APPROVAL     # above the limit: a person again
    assert led.verify_chain() is None   # hash chain intact after the setting change


def test_limit_change_without_approval_is_denied(rig):
    gate, led, _ = rig
    r = gate.commit_setting_change(limit_change("2000.00"), None)
    assert r.outcome is Outcome.DENIED and "requires approval" in r.reason
    assert gate.auto_approve_limit is None
    assert [k for k, _ in _setting_entries(led)] == ["setting_attempt", "setting_decision"]


@pytest.mark.parametrize("approver", ["synthetic-policy-owner", " Synthetic-Policy-Owner "])
def test_self_approved_limit_change_is_denied(rig, approver):
    gate, _, _ = rig
    change = limit_change("2000.00")
    r = gate.commit_setting_change(change, approve_change(change, approver_id=approver))
    assert (r.outcome, r.reason) == (Outcome.DENIED, "approver proposed this action and cannot approve it")
    assert gate.auto_approve_limit is None


@pytest.mark.parametrize("bad", [
    dict(proposal_hash="0" * 64),                                  # approval for some other change
    dict(decision=AD.REJECT),
    dict(expires_at=T0 + timedelta(minutes=1)),                    # clock is T0+5m
    dict(revoked_at=T0 + timedelta(minutes=2)),
])
def test_invalid_approval_for_limit_change_is_denied(rig, bad):
    gate, _, _ = rig
    change = limit_change("2000.00")
    assert gate.commit_setting_change(change, approve_change(change, **bad)).outcome is Outcome.DENIED
    assert gate.auto_approve_limit is None


def test_approval_for_a_smaller_limit_cannot_be_reused_for_a_bigger_one(rig):
    gate, _, _ = rig
    small = limit_change("500.00")
    big = limit_change("50000.00")
    assert gate.commit_setting_change(big, approve_change(small)).outcome is Outcome.DENIED
    assert gate.auto_approve_limit is None


def test_stale_or_replayed_limit_change_is_denied(rig):
    gate, led, _ = rig
    first = limit_change("2000.00")
    assert gate.commit_setting_change(first, approve_change(first)).outcome is Outcome.EXECUTED
    assert gate.commit_setting_change(first, approve_change(first)).outcome is Outcome.DENIED   # replay
    lower = limit_change("1000.00", old="2000.00", change_id="CHG-2")
    assert gate.commit_setting_change(lower, approve_change(lower)).outcome is Outcome.EXECUTED
    removed = limit_change(None, old="1000.00", change_id="CHG-3")
    assert gate.commit_setting_change(removed, approve_change(removed)).outcome is Outcome.EXECUTED
    assert gate.auto_approve_limit is None
    changes = [(p["old_value"], p["new_value"]) for k, p in _setting_entries(led) if k == "setting_changed"]
    assert changes == [(None, "2000.00"), ("2000.00", "1000.00"), ("1000.00", None)]


@pytest.mark.parametrize("value", [-1, "-0.01", "NaN", "Infinity"])
def test_invalid_limit_values_are_rejected(value):
    with pytest.raises(ValueError):
        limit_change(value)


def test_float_limit_rejected():
    with pytest.raises((TypeError, ValueError)):
        SettingChange(change_id="C", setting="auto_approve_limit", old_value=None, new_value=2000.0,
                      requested_by="x", created_at=T0)


def test_only_auto_approve_limit_can_be_changed():
    with pytest.raises(ValueError):
        SettingChange(change_id="C", setting="vendor_known_default", old_value=None, new_value=D("1"),
                      requested_by="x", created_at=T0)


@pytest.mark.parametrize("with_approval", [False, True])
def test_near_duplicate_cannot_be_paid(rig, with_approval):
    gate, _, ap = rig
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({K.NEAR_DUPLICATE_INVOICE}))
    p = make_proposal(action=A.APPROVE_FOR_PAYMENT)
    result = gate.commit(p, ctx, approve(p) if with_approval else None)
    assert (result.outcome, result.rule_id) == (Outcome.DENIED, "AP-PAY-EXC-01")
    assert ap.write_count == 0


def test_near_duplicate_can_be_held(rig):
    gate, _, ap = rig
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({K.NEAR_DUPLICATE_INVOICE}))
    result = gate.commit(make_proposal(action=A.HOLD_INVOICE), ctx)
    assert (result.outcome, result.rule_id) == (Outcome.EXECUTED, "AP-HOLD-01")
    assert ap.write_count == 1


def test_removing_auto_approve_limit_restores_human_payment_approval(rig):
    gate, led, ap = rig
    enabled = limit_change("2000.00")
    assert gate.commit_setting_change(enabled, approve_change(enabled)).outcome is Outcome.EXECUTED
    assert gate.commit(_clean_payment(), CLEAN).outcome is Outcome.EXECUTED
    removed = limit_change(None, old="2000.00", change_id="CHG-2")
    assert gate.commit_setting_change(removed, approve_change(removed)).outcome is Outcome.EXECUTED
    next_payment = _clean_payment().model_copy(update={
        "proposal_id": "P-AFTER-REMOVAL", "idempotency_key": "IDEM-AFTER-REMOVAL",
    })
    result = gate.commit(next_payment, CLEAN)
    assert (result.outcome, result.rule_id) == (Outcome.PENDING_APPROVAL, "AP-PAY-CLEAN-01")
    assert ap.write_count == 1
    assert gate.auto_approve_limit is None
    assert led.verify_chain() is None
