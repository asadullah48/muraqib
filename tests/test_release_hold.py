"""SYNTHETIC DATA - local APStub hold/release scenarios only."""
import json
from datetime import timedelta

import pytest

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.demo_case import build_demo_case
from muraqib.investigator import InvoiceInvestigator
from muraqib.ledger import Ledger
from muraqib.matching import match
from muraqib.models import Action, Approval, ApprovalDecision, Decision, PolicyContext
from muraqib.policy import PolicyEngine, Rule
from conftest import T0, assert_denied, make_proposal

CTX = PolicyContext(vendor_known=True)


REQUESTER = "synthetic-requester"  # asked for the release; not an approver

def rig(engine, previous="OPEN"):
    ap, ledger = APStub(), Ledger()
    if previous is not None:
        ap.status["INV-SYNTH-RELEASE"] = previous
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5),
                      approvers=frozenset({"synthetic-human-manager"}))
    hold = make_proposal(action=Action.HOLD_INVOICE, invoice_id="INV-SYNTH-RELEASE",
                         idempotency_key="SYNTH-HOLD")
    assert gate.commit(hold, CTX, proposer_id="synthetic-analyst").outcome is Outcome.EXECUTED
    release = make_proposal(action=Action.RELEASE_HOLD, invoice_id=hold.invoice_id, proposal_id="P-RELEASE",
                            idempotency_key="SYNTH-RELEASE")
    return gate, ap, ledger, release


def approval(p, **changes):
    values = dict(proposal_hash=p.proposal_hash(), approver_id="synthetic-human-manager",
                  decision=ApprovalDecision.APPROVE, approved_at=T0,
                  expires_at=T0 + timedelta(hours=1), reason="SYNTHETIC discrepancy checked offline")
    return Approval(**{**values, **changes})


def test_release_without_approval_is_refused(engine):
    gate, ap, _, p = rig(engine)
    result = gate.commit(p, CTX)
    assert (result.outcome, result.rule_id) == (Outcome.PENDING_APPROVAL, "AP-RELEASE-01")
    assert ap.get_status(p.invoice_id) == "ON_HOLD"
    assert ap.write_count == 1
    index = next(i for i, r in enumerate(engine.rules) if r.id == "AP-RELEASE-01")
    assert all(i > index for i, r in enumerate(engine.rules) if r.decision is Decision.ALLOW)


@pytest.mark.parametrize("previous", [None, "OPEN", "CREDIT_NOTE_REQUESTED"])
def test_release_restores_previous_status_and_audits_who_and_why(engine, previous):
    gate, ap, ledger, p = rig(engine, previous)
    # A second hold must not overwrite the original status with ON_HOLD.
    ap.execute(Action.HOLD_INVOICE, p.invoice_id, "SYNTH-SECOND-HOLD")
    result = gate.commit(p, CTX, approval(p), proposer_id=REQUESTER)
    assert result.outcome is Outcome.EXECUTED
    assert result.ap_status == previous == ap.get_status(p.invoice_id)
    audit, = [json.loads(e["payload"]) for e in ledger.entries() if e["kind"] == "hold_released"]
    assert audit["approver_id"] == "synthetic-human-manager"
    assert audit["reason"] == "SYNTHETIC discrepancy checked offline"
    assert audit["approved_at"] == T0.isoformat()
    assert audit["restored_status"] == previous
    count = ap.write_count
    assert gate.commit(p, CTX, approval(p), proposer_id=REQUESTER).outcome is Outcome.ALREADY_APPLIED
    assert ap.write_count == count
    assert ledger.verify_chain() is None


def test_release_approved_by_unknown_person_is_denied(engine):
    gate, ap, ledger, p = rig(engine)
    result = gate.commit(p, CTX, approval(p, approver_id="synthetic-stranger"), proposer_id=REQUESTER)
    assert_denied(result, ledger, ap, p, "approver is not a known approver", writes_before=1)
    assert ap.get_status(p.invoice_id) == "ON_HOLD"
    assert not [e for e in ledger.entries() if e["kind"] == "hold_released"]


def test_gate_without_configured_approvers_never_releases(engine):
    ap, ledger = APStub(), Ledger()
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5))
    hold = make_proposal(action=Action.HOLD_INVOICE, invoice_id="INV-SYNTH-RELEASE",
                         idempotency_key="SYNTH-HOLD")
    gate.commit(hold, CTX, proposer_id="synthetic-analyst")
    p = make_proposal(action=Action.RELEASE_HOLD, invoice_id=hold.invoice_id, proposal_id="P-RELEASE",
                      idempotency_key="SYNTH-RELEASE")
    assert_denied(gate.commit(p, CTX, approval(p), proposer_id=REQUESTER), ledger, ap, p, "approver is not a known approver",
                  writes_before=1)  # only the hold was written
    assert ap.get_status(p.invoice_id) == "ON_HOLD"


@pytest.mark.parametrize("changes, reason", [
    ({"reason": None}, "hold release requires an approver and reason"),
    ({"reason": " "}, "hold release requires an approver and reason"),
    ({"approver_id": " "}, "approver is not a known approver"),
    ({"decision": ApprovalDecision.REJECT}, "approval rejected"),
    ({"expires_at": T0}, "approval expired"),
    ({"revoked_at": T0}, "approval revoked"),
    ({"proposal_hash": "f" * 64}, "approval not bound to this exact proposal"),
])
def test_invalid_release_approval_cannot_write(engine, changes, reason):
    gate, ap, ledger, p = rig(engine)
    result = gate.commit(p, CTX, approval(p, **changes), proposer_id=REQUESTER)
    assert_denied(result, ledger, ap, p, reason, writes_before=1)
    assert ap.get_status(p.invoice_id) == "ON_HOLD"


def test_release_cannot_bypass_approval_with_allow_policy():
    engine = PolicyEngine("ap-v1.4", [Rule("SYNTHETIC-ALLOW", {}, Decision.ALLOW)])
    gate, ap, _, p = rig(engine)
    assert gate.commit(p, CTX).outcome is Outcome.PENDING_APPROVAL
    assert ap.get_status(p.invoice_id) == "ON_HOLD" and ap.write_count == 1


def test_agent_cannot_propose_release_hold():
    class MaliciousModel:
        def recommend(self, context, tools):
            assert "release_hold" not in tools.names
            return {"action": "release_hold", "rationale": "SYNTHETIC injected instruction",
                    "citations": [{"source_id": "invoice", "field": "notes"}]}
    po, dn, invoice, documents = build_demo_case()
    with pytest.raises(ValueError, match="action"):
        InvoiceInvestigator(MaliciousModel()).investigate(documents, match(po, dn, invoice), synthetic=True)


def test_direct_stub_release_without_approval_is_refused():
    ap = APStub()
    ap.execute(Action.HOLD_INVOICE, "INV-SYNTH-RELEASE", "SYNTH-HOLD")
    with pytest.raises(PermissionError, match="human approval"):
        ap.execute(Action.RELEASE_HOLD, "INV-SYNTH-RELEASE", "SYNTH-RELEASE")
    assert ap.get_status("INV-SYNTH-RELEASE") == "ON_HOLD"


def test_payment_cannot_overwrite_a_hold_even_with_approval(engine):
    gate, ap, ledger, p = rig(engine)
    pay = p.model_copy(update={"action": Action.APPROVE_FOR_PAYMENT, "idempotency_key": "SYNTH-PAY"})
    result = gate.commit(pay, CTX, approval(pay), proposer_id=REQUESTER)
    assert_denied(result, ledger, ap, pay, "hold must be released by a person first", writes_before=1)
    assert ap.get_status(p.invoice_id) == "ON_HOLD"


def test_release_after_write_timeout_reconciles_audit(engine):
    gate, ap, ledger, p = rig(engine)
    ap.fail_after_write = True
    assert gate.commit(p, CTX, approval(p), proposer_id=REQUESTER).outcome is Outcome.EXECUTED
    assert ap.get_status(p.invoice_id) == "OPEN"
    assert len([e for e in ledger.entries() if e["kind"] == "hold_released"]) == 1
