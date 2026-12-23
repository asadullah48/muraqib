"""SYNTHETIC DATA - commit gate hardening.

Every denial asserts the exact reason, that AP was not written, and that the
ledger pairs the attempt row with a decision row for that proposal.
"""
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.ledger import Ledger
from muraqib.case_service import ApprovalError, CaseService
from muraqib.demo_cases import build_demo_records
from muraqib.models import (
    Action, Approval, ApprovalDecision, DiscrepancyKind, PolicyContext, SettingChange,
)

from conftest import T0, assert_denied, make_proposal, rows_for as _rows

NOW = T0 + timedelta(minutes=5)
APPROVER, PROPOSER = "synthetic-manager", "synthetic-analyst"
CLEAN = PolicyContext(vendor_known=True)
EXC = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({DiscrepancyKind.PRICE_OVER_TOLERANCE}))
REASON = "SYNTHETIC evidence checked"
KINDS = ["payment", "credit_note", "release_hold"]


def _gate(engine):
    ledger, ap = Ledger(), APStub()
    return CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({APPROVER})), ledger, ap


def _approval(p, approver=APPROVER, **kw):
    return Approval(**{"proposal_hash": p.proposal_hash(), "approver_id": approver,
                       "decision": ApprovalDecision.APPROVE, "approved_at": T0,
                       "expires_at": T0 + timedelta(hours=1), "reason": REASON, **kw})



def _case(gate, kind):
    """(proposal needing approval, policy context, AP writes made while setting it up)."""
    if kind == "payment":
        return make_proposal(action=Action.APPROVE_FOR_PAYMENT), CLEAN, 0
    if kind == "credit_note":
        return make_proposal(), EXC, 0
    hold = make_proposal(action=Action.HOLD_INVOICE, proposal_id="P-HOLD", idempotency_key="H")
    assert gate.commit(hold, CLEAN, proposer_id=PROPOSER).outcome is Outcome.EXECUTED
    return make_proposal(action=Action.RELEASE_HOLD, proposal_id="P-REL", idempotency_key="R"), CLEAN, 1


# 1) Separation of duties: one shared rule for payments, credit notes and hold release.
@pytest.mark.parametrize("kind", KINDS)
def test_gate_denies_self_approval(engine, kind):
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p), proposer_id=APPROVER)
    assert_denied(r, ledger, ap, p, "approver proposed this action and cannot approve it", before)


@pytest.mark.parametrize("kind", KINDS)
def test_gate_denies_unlisted_approver(engine, kind):
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p, approver="synthetic-stranger"), proposer_id=PROPOSER)
    assert_denied(r, ledger, ap, p, "approver is not a known approver", before)


@pytest.mark.parametrize("kind", KINDS)
def test_gate_executes_with_listed_approver_who_did_not_propose(engine, kind):
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p), proposer_id=PROPOSER)
    assert r.outcome is Outcome.EXECUTED and ap.write_count == before + 1
    assert [kind for kind, _ in _rows(ledger, p)][:2] == ["attempt", "decision"]


@pytest.mark.parametrize("kind", KINDS)
def test_gate_denies_approval_when_no_proposer_is_known(engine, kind):
    """A release with proposer_id=None is refused like any other write, even though the hold has a proposer."""
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p))
    assert_denied(r, ledger, ap, p, "approval has no recorded proposer", before)
    if kind == "release_hold":
        assert ap.get_status(p.invoice_id) == "ON_HOLD"



# Blank or whitespace-only names never count as approvers, whatever the list says.
@pytest.mark.parametrize("approvers", [frozenset({" ", APPROVER}), frozenset()], ids=["blank-entry", "empty-list"])
@pytest.mark.parametrize("kind", KINDS)
def test_blank_approver_is_denied(engine, kind, approvers):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=approvers)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p, approver="  "), proposer_id=PROPOSER)
    assert_denied(r, ledger, ap, p, "approver is not a known approver", before)

# 2) Datetimes without a timezone are refused before any ledger row is written.
NAIVE = NOW.replace(tzinfo=None)


@pytest.mark.parametrize("field", ["approved_at", "expires_at", "revoked_at"])
def test_approval_without_timezone_is_rejected_at_construction(field):
    p = make_proposal()
    with pytest.raises(ValidationError, match="timezone"):
        _approval(p, **{field: NAIVE})


@pytest.mark.parametrize("field", ["approved_at", "expires_at", "revoked_at"])
def test_gate_rejects_timezone_less_approval_before_attempt_row(engine, field):
    """model_copy skips validation, so the gate re-checks before it writes anything."""
    gate, ledger, ap = _gate(engine)
    p = make_proposal()
    bad = _approval(p).model_copy(update={field: NAIVE})
    with pytest.raises(ValidationError, match="timezone"):
        gate.commit(p, EXC, bad, proposer_id=PROPOSER)
    assert ledger.entries() == [] and ap.write_count == 0



@pytest.mark.parametrize("field", ["approved_at", "expires_at", "revoked_at"])
def test_setting_change_rejects_timezone_less_approval_before_attempt_row(engine, field):
    """Same re-check as commit(): no setting_attempt row, no change, no write."""
    gate, ledger, ap = _gate(engine)
    change = SettingChange(change_id="CHG-TZ", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by="synthetic-owner", created_at=T0)
    good = Approval(proposal_hash=change.change_hash(), approver_id="synthetic-controller",
                    decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    with pytest.raises(ValidationError, match="timezone"):
        gate.commit_setting_change(change, good.model_copy(update={field: NAIVE}))
    assert ledger.entries() == [] and ap.write_count == 0 and gate.auto_approve_limit is None

def test_already_applied_replay_writes_a_decision_row(engine):
    gate, ledger, ap = _gate(engine)
    p = make_proposal(action=Action.HOLD_INVOICE)
    assert gate.commit(p, CLEAN, proposer_id=PROPOSER).outcome is Outcome.EXECUTED
    r = gate.commit(p, CLEAN, proposer_id=PROPOSER)
    assert (r.outcome, r.reason) == (Outcome.ALREADY_APPLIED, "idempotency key already applied")
    assert ap.write_count == 1  # the first write only; the replay wrote nothing
    kinds = [kind for kind, _ in _rows(ledger, p)]
    assert kinds.count("attempt") == kinds.count("decision") == 2
    replay = _rows(ledger, p)[kinds.index("attempt", 1):]
    assert [kind for kind, _ in replay] == ["attempt", "decision", "reconciliation"]
    assert replay[1][1]["decision"] == "ALREADY_APPLIED"


# 3) Any revoked_at means revoked, including one dated after the gate clock.
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("revoked_at", [NOW - timedelta(minutes=1), NOW, NOW + timedelta(minutes=30)],
                         ids=["past", "now", "future"])
def test_any_revoked_at_is_revoked(engine, kind, revoked_at):
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p, revoked_at=revoked_at), proposer_id=PROPOSER)
    assert_denied(r, ledger, ap, p, "approval revoked", before)


# 4) Names compare one way everywhere: strip + casefold ("Straße" == "STRASSE").
def test_approver_list_matches_by_casefold(engine):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({"straße-manager"}))
    p = make_proposal(action=Action.APPROVE_FOR_PAYMENT)
    r = gate.commit(p, CLEAN, _approval(p, approver=" STRASSE-MANAGER "), proposer_id=PROPOSER)
    assert r.outcome is Outcome.EXECUTED and ap.write_count == 1
    assert [kind for kind, _ in _rows(ledger, p)][:2] == ["attempt", "decision"]


def test_self_approval_matches_by_casefold(engine):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({"straße-manager"}))
    p = make_proposal(action=Action.APPROVE_FOR_PAYMENT)
    r = gate.commit(p, CLEAN, _approval(p, approver="STRASSE-MANAGER"), proposer_id=" Straße-Manager")
    assert_denied(r, ledger, ap, p, "approver proposed this action and cannot approve it")


def test_setting_change_self_approval_matches_by_casefold(engine):
    gate, ledger, ap = _gate(engine)
    change = SettingChange(change_id="CHG-SS", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by="Straße-Owner", created_at=T0)
    approval = Approval(proposal_hash=change.change_hash(), approver_id="STRASSE-OWNER",
                        decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    r = gate.commit_setting_change(change, approval)
    assert (r.outcome, r.reason) == (Outcome.DENIED, "approver proposed this action and cannot approve it")
    assert gate.auto_approve_limit is None and ap.write_count == 0
    kinds = [e["kind"] for e in ledger.entries()]
    assert kinds == ["setting_attempt", "setting_decision"]



def test_release_records_one_canonical_approver_name(engine):
    """An approval sent straight to the gate as " Synthetic-MANAGER " is stored and logged canonically."""
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, "release_hold")
    r = gate.commit(p, ctx, _approval(p, approver=" Synthetic-MANAGER "), proposer_id=PROPOSER)
    assert (r.outcome, r.reason) == (Outcome.EXECUTED, "executed and reconciled")
    assert ap.write_count == before + 1 and ap.lookup("R")["approved_by"] == APPROVER
    rows = _rows(ledger, p)
    assert [kind for kind, _ in rows] == ["attempt", "decision", "intent", "result", "hold_released",
                                          "reconciliation"]
    named = {payload["approver_id"] for _, payload in rows if "approver_id" in payload}
    assert named == {APPROVER}


def test_setting_change_records_canonical_names(engine):
    gate, ledger, ap = _gate(engine)
    change = SettingChange(change_id="CHG-CN", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by=" Synthetic-OWNER", created_at=T0)
    approval = Approval(proposal_hash=change.change_hash(), approver_id=" Synthetic-MANAGER ",
                        decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    r = gate.commit_setting_change(change, approval)
    assert (r.outcome, r.reason) == (Outcome.EXECUTED, "setting changed") and ap.write_count == 0
    rows = [(e["kind"], json.loads(e["payload"])) for e in ledger.entries()]
    assert [kind for kind, _ in rows] == ["setting_attempt", "setting_changed"]
    assert {pl["requested_by"] for _, pl in rows} == {"synthetic-owner"}
    assert rows[1][1]["approver_id"] == APPROVER

def test_case_route_accepts_padded_mixed_case_actor_and_records_canonical_name(engine):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({"demo-manager"}))
    cases = CaseService(build_demo_records(engine.version), gate=gate, ledger=ledger, policy=engine,
                        clock=lambda: NOW)
    approval = cases.create_approval("CASE-CLEAN", actor_id=" Demo-Manager ",
                                     decision=ApprovalDecision.APPROVE, reason=REASON)
    assert approval.approver_id == "demo-manager"
    with pytest.raises(ApprovalError, match="^approver proposed this action and cannot approve it$"):
        cases.create_approval("CASE-CLEAN", actor_id="DEMO-ANALYST",
                              decision=ApprovalDecision.APPROVE, reason=REASON)
    assert cases.commit("CASE-CLEAN").outcome is Outcome.EXECUTED and ap.write_count == 1


# 5) Setting changes use the same separation-of-duties rule as every other protected write.
@pytest.mark.parametrize("approver, requester, expected", [
    ("random-stranger", "analyst", "approver is not a known approver"),
    (" x ", "", "approval has no recorded proposer"),
    ("mgr", "mgr", "approver proposed this action and cannot approve it"),
], ids=["unlisted-approver", "blank-requester", "self-approval"])
def test_setting_change_separation_of_duties_denied(engine, approver, requester, expected):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({"mgr"}))
    change = SettingChange(change_id="CHG-SOD", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by=requester, created_at=T0)
    approval = Approval(proposal_hash=change.change_hash(), approver_id=approver,
                        decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    r = gate.commit_setting_change(change, approval)
    assert (r.outcome, r.reason) == (Outcome.DENIED, expected)
    assert gate.auto_approve_limit is None and ap.write_count == 0
    rows = [(e["kind"], json.loads(e["payload"])) for e in ledger.entries()]
    assert [kind for kind, _ in rows] == ["setting_attempt", "setting_decision"]
    assert (rows[1][1]["decision"], rows[1][1]["reason"]) == ("DENY", expected)


def test_setting_change_listed_approver_who_did_not_request_executes(engine):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({"mgr"}))
    change = SettingChange(change_id="CHG-OK", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by="analyst", created_at=T0)
    approval = Approval(proposal_hash=change.change_hash(), approver_id="mgr",
                        decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    r = gate.commit_setting_change(change, approval)
    assert (r.outcome, r.reason) == (Outcome.EXECUTED, "setting changed")
    assert gate.auto_approve_limit == Decimal("2000.00") and ap.write_count == 0
    assert [e["kind"] for e in ledger.entries()] == ["setting_attempt", "setting_changed"]


# 6) Invisible format characters (Unicode category Cf) are not a name.
ZERO_WIDTH = ["​", "​​", " ​ "]


@pytest.mark.parametrize("blank", ZERO_WIDTH, ids=["zwsp", "zwsp-x2", "padded-zwsp"])
@pytest.mark.parametrize("kind", KINDS)
def test_zero_width_proposer_is_no_recorded_proposer(engine, kind, blank):
    gate, ledger, ap = _gate(engine)
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p), proposer_id=blank)
    assert_denied(r, ledger, ap, p, "approval has no recorded proposer", before)


@pytest.mark.parametrize("blank", ZERO_WIDTH, ids=["zwsp", "zwsp-x2", "padded-zwsp"])
def test_zero_width_requester_is_no_recorded_proposer_for_setting_change(engine, blank):
    gate, ledger, ap = _gate(engine)
    change = SettingChange(change_id="CHG-ZW", setting="auto_approve_limit", old_value=None,
                           new_value=Decimal("2000.00"), requested_by=blank, created_at=T0)
    approval = Approval(proposal_hash=change.change_hash(), approver_id=APPROVER,
                        decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    r = gate.commit_setting_change(change, approval)
    assert (r.outcome, r.reason) == (Outcome.DENIED, "approval has no recorded proposer")
    assert gate.auto_approve_limit is None
    assert [e["kind"] for e in ledger.entries()] == ["setting_attempt", "setting_decision"]


@pytest.mark.parametrize("blank", ZERO_WIDTH, ids=["zwsp", "zwsp-x2", "padded-zwsp"])
def test_hold_proposed_by_zero_width_name_has_no_recorded_proposer(engine, blank):
    gate, ledger, ap = _gate(engine)
    hold = make_proposal(action=Action.HOLD_INVOICE, proposal_id="P-HOLD", idempotency_key="H")
    assert gate.commit(hold, CLEAN, proposer_id=blank).outcome is Outcome.EXECUTED
    p = make_proposal(action=Action.RELEASE_HOLD, proposal_id="P-REL", idempotency_key="R")
    r = gate.commit(p, CLEAN, _approval(p), proposer_id=PROPOSER)
    assert_denied(r, ledger, ap, p, "hold has no recorded proposer", 1)


@pytest.mark.parametrize("blank", ZERO_WIDTH + ["‍﻿‌"], ids=["zwsp", "zwsp-x2", "padded-zwsp", "zwj-bom-zwnj"])
@pytest.mark.parametrize("kind", KINDS)
def test_zero_width_approver_approves_nobody(engine, kind, blank):
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(engine, ledger, ap, clock=lambda: NOW, approvers=frozenset({APPROVER, blank}))
    p, ctx, before = _case(gate, kind)
    r = gate.commit(p, ctx, _approval(p, approver=blank), proposer_id=PROPOSER)
    assert_denied(r, ledger, ap, p, "approver is not a known approver", before)


@pytest.mark.parametrize("name, expected", [
    ("Synthetic-Manager", "synthetic-manager"),
    (" Müller-Ålesund ", "müller-ålesund"),
    ("Straße", "strasse"),
    ("محمد", "محمد"),
    ("José​", "josé"),
])
def test_norm_name_keeps_real_letters(name, expected):
    from muraqib.models import norm_name
    assert norm_name(name) == expected
