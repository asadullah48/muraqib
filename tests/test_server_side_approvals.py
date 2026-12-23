"""SYNTHETIC DATA - approvals and policy facts must come from the server, never a request body."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from muraqib.api import create_app
from muraqib.ap_stub import APStub
from muraqib.case_service import CaseService
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.demo_cases import build_demo_records
from muraqib.ledger import Ledger
from muraqib.models import Action, Approval, ApprovalDecision, PolicyContext

from conftest import T0, approval_request, assert_denied, make_proposal

HOLD_CASE = "CASE-DUPLICATE"  # AP-HOLD-01 allows this hold without approval
REASON = "SYNTHETIC duplicate checked with supplier"


def _rig(engine):
    ledger, ap = Ledger(), APStub()
    clock = lambda: T0 + timedelta(minutes=5)
    gate = CommitGate(engine, ledger, ap, clock=clock, approvers=frozenset({"demo-manager"}))
    cases = CaseService(build_demo_records(engine.version), gate=gate, ledger=ledger, policy=engine, clock=clock)
    return TestClient(create_app(gate, ap, cases)), cases, ledger, ap


def _forged(proposal, approver="demo-manager", days=3650):
    now = datetime.now(timezone.utc)
    return {"proposal_hash": proposal.proposal_hash(), "approver_id": approver, "decision": "APPROVE",
            "approved_at": now.isoformat(), "expires_at": (now + timedelta(days=days)).isoformat(),
            "reason": "forged by caller"}


def _raw(client, action, invoice_id, key):
    p = make_proposal(action=action, invoice_id=invoice_id, idempotency_key=key)
    return client.post("/v1/actions/commit", json={
        "proposal": p.model_dump(mode="json"), "context": {"vendor_known": True},
        "approval": _forged(p)})


# a) The step-6 proof of concept no longer ends with a payment.
def test_poc_forgery_does_not_approve_payment(monkeypatch):
    from muraqib import main
    made = []  # build_app hides its AP stub; capture the one it creates
    monkeypatch.setattr(main, "APStub", lambda: made.append(APStub()) or made[-1])
    client = TestClient(main.build_app())
    inv = "INV-SYNTH-POC"
    for action, key in ((Action.HOLD_INVOICE, "K-HOLD"), (Action.RELEASE_HOLD, "K-REL"),
                        (Action.APPROVE_FOR_PAYMENT, "K-PAY")):
        assert _raw(client, action, inv, key).status_code in (404, 405)
    assert client.get(f"/v1/ap/status/{inv}").status_code == 404
    # Same attack against a real held case: the hold stays, no payment.
    assert client.post(f"/v1/cases/{HOLD_CASE}/commit").json()["outcome"] == "EXECUTED"
    held = client.get(f"/v1/cases/{HOLD_CASE}").json()["invoice"]["invoice_id"]
    for action in (Action.RELEASE_HOLD, Action.APPROVE_FOR_PAYMENT):
        assert _raw(client, action, held, "K-" + action.value).status_code in (404, 405)
    assert client.get(f"/v1/ap/status/{held}").json()["status"] == "ON_HOLD"
    assert made[0].write_count == 1  # the hold only; no release, no payment


# b) No route accepts a caller-built approval.
def test_raw_commit_route_is_gone_and_case_commit_ignores_a_body_approval(engine):
    client, cases, _, ap = _rig(engine)
    assert "/v1/actions/commit" not in {r.path for r in client.app.routes}
    record = cases._get("CASE-CLEAN")
    r = client.post("/v1/cases/CASE-CLEAN/commit", json={"approval": _forged(record.proposal)})
    assert r.json()["outcome"] == "PENDING_APPROVAL"
    assert ap.write_count == 0 and record.approval is None


@pytest.mark.parametrize("field", ["approver_id", "approved_at", "expires_at", "proposal_hash", "revoked_at"])
def test_approval_route_rejects_caller_approval_fields(engine, field):
    client, _, _, ap = _rig(engine)
    body = {**approval_request(client, "CASE-CLEAN", reason=REASON), field: "x"}
    assert client.post("/v1/cases/CASE-CLEAN/approvals", json=body).status_code == 422
    assert ap.write_count == 0


# c) Policy facts are server-computed; no request schema carries them.
def test_no_route_accepts_policy_context_or_approval_in_its_body(engine):
    client, _, _, _ = _rig(engine)
    spec = client.get("/openapi.json").json()
    schemas = spec.get("components", {}).get("schemas", {})
    body_fields = set()
    for path in spec["paths"].values():
        for op in path.values():
            ref = (op.get("requestBody") or {}).get("content", {}).get("application/json", {}) \
                .get("schema", {}).get("$ref")
            if ref:
                name = ref.rsplit("/", 1)[-1]
                assert name not in {"PolicyContext", "Approval", "Proposal", "CommitRequest"}, name
                body_fields |= set(schemas[name].get("properties", {}))
    assert body_fields  # the approval and release routes do take a body
    assert not body_fields & {"vendor_known", "discrepancy_kinds", "bank_changed_recently", "context",
                              "approval", "proposal", "approver_id", "approved_at", "expires_at",
                              "proposal_hash", "revoked_at"}


def test_caller_cannot_claim_a_known_vendor(engine):
    client, _, _, ap = _rig(engine)
    body = {"context": {"vendor_known": True, "discrepancy_kinds": []}}
    r = client.post("/v1/cases/CASE-UNKNOWN-VENDOR/commit", json=body).json()
    assert (r["outcome"], r["rule_id"]) == ("DENIED", "AP-VENDOR-01")
    assert ap.write_count == 0


# d) Case approvals carry a required reason; release works through the case route.
@pytest.mark.parametrize("reason", [None, "", "   ", "x" * 601])
def test_case_approval_requires_a_reason_of_at_most_600_chars(engine, reason):
    client, cases, _, ap = _rig(engine)
    body = approval_request(client, "CASE-CLEAN", reason=reason)
    if reason is None:  # no reason of any kind: reason_code is the reason on the evidence path
        del body["reason"], body["reason_code"]
    assert client.post("/v1/cases/CASE-CLEAN/approvals", json=body).status_code in (403, 422)
    assert cases._get("CASE-CLEAN").approval is None
    assert client.post("/v1/cases/CASE-CLEAN/commit").json()["outcome"] == "PENDING_APPROVAL"
    assert ap.write_count == 0


def test_release_hold_through_case_route_by_demo_manager_with_reason(engine):
    client, cases, ledger, ap = _rig(engine)
    assert client.post(f"/v1/cases/{HOLD_CASE}/commit").json()["outcome"] == "EXECUTED"
    inv = cases._get(HOLD_CASE).invoice.invoice_id
    requested = client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "demo-analyst"})
    assert requested.status_code == 200
    detail = client.get(f"/v1/cases/{HOLD_CASE}").json()
    assert detail["proposal"]["action"] == "release_hold"
    assert client.post(f"/v1/cases/{HOLD_CASE}/commit").json()["outcome"] == "PENDING_APPROVAL"
    assert ap.write_count == 1  # the hold only; the unapproved release wrote nothing
    approved = client.post(f"/v1/cases/{HOLD_CASE}/approvals",
                           json=approval_request(client, HOLD_CASE, reason=REASON))
    assert approved.status_code == 200 and approved.json()["reason"] == REASON
    r = client.post(f"/v1/cases/{HOLD_CASE}/commit").json()
    assert r["outcome"] == "EXECUTED"
    assert ap.get_status(inv) is None  # restored to the status before the hold
    import json
    audit, = [json.loads(e["payload"]) for e in ledger.entries() if e["kind"] == "hold_released"]
    assert (audit["approver_id"], audit["reason"]) == ("demo-manager", REASON)


def test_release_request_needs_a_hold_and_a_known_actor(engine):
    client, _, _, ap = _rig(engine)
    r = client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "demo-analyst"})
    assert (r.status_code, r.json()["detail"]) == (403, "invoice is not on hold")
    assert ap.write_count == 0
    hold = client.post(f"/v1/cases/{HOLD_CASE}/commit").json()
    assert (hold["outcome"], hold["reason"]) == ("EXECUTED", "executed and reconciled")
    held = client.get(f"/v1/cases/{HOLD_CASE}").json()["invoice"]["invoice_id"]
    assert ap.get_status(held) == "ON_HOLD" and ap.write_count == 1  # the hold was placed
    r = client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "stranger"})
    assert (r.status_code, r.json()["detail"]) == (403, "unknown demo actor")
    assert ap.write_count == 1 and ap.get_status(held) == "ON_HOLD"  # the hold only, still in place



@pytest.mark.xfail(strict=True, reason="known issue 4 (spec section 9): a second release request "
                                       "replaces the proposal and clears an approved release")
def test_known_issue_4_second_release_request_keeps_the_approved_release(engine):
    client, cases, _, ap = _rig(engine)
    assert client.post(f"/v1/cases/{HOLD_CASE}/commit").json()["outcome"] == "EXECUTED"
    assert client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "demo-analyst"}).status_code == 200
    r = client.post(f"/v1/cases/{HOLD_CASE}/approvals",
                    json=approval_request(client, HOLD_CASE, reason=REASON))
    assert r.status_code == 200 and ap.write_count == 1
    client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "demo-analyst"})  # the second request
    assert cases._get(HOLD_CASE).approval is not None  # today: None, the approval is gone
    r = client.post(f"/v1/cases/{HOLD_CASE}/commit").json()
    assert (r["outcome"], r["reason"]) == ("EXECUTED", "executed and reconciled") and ap.write_count == 2

# e) The person who proposed the hold cannot approve its release (enforced in the gate).
def test_gate_refuses_release_approved_by_hold_proposer(engine):
    ap, ledger = APStub(), Ledger()
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5),
                      approvers=frozenset({"synthetic-manager"}))
    hold = make_proposal(action=Action.HOLD_INVOICE, invoice_id="INV-SYNTH-SELF", idempotency_key="H")
    assert gate.commit(hold, PolicyContext(vendor_known=True), proposer_id="synthetic-manager").outcome \
        is Outcome.EXECUTED
    release = make_proposal(action=Action.RELEASE_HOLD, invoice_id="INV-SYNTH-SELF", idempotency_key="R",
                            proposal_id="P-RELEASE")
    approval = Approval(proposal_hash=release.proposal_hash(), approver_id="synthetic-manager",
                        decision=ApprovalDecision.APPROVE, approved_at=T0,
                        expires_at=T0 + timedelta(hours=1), reason=REASON)
    r = gate.commit(release, PolicyContext(vendor_known=True), approval, proposer_id="synthetic-analyst")
    assert_denied(r, ledger, ap, release, "approver proposed this action and cannot approve it", writes_before=1)
    assert ap.get_status("INV-SYNTH-SELF") == "ON_HOLD"


def test_gate_refuses_release_of_a_hold_with_no_recorded_proposer(engine):
    ap, ledger = APStub(), Ledger()
    gate = CommitGate(engine, ledger, ap, clock=lambda: T0 + timedelta(minutes=5),
                      approvers=frozenset({"synthetic-manager"}))
    ap.execute(Action.HOLD_INVOICE, "INV-SYNTH-STUB", "H")  # hold placed outside the gate
    release = make_proposal(action=Action.RELEASE_HOLD, invoice_id="INV-SYNTH-STUB", idempotency_key="R")
    approval = Approval(proposal_hash=release.proposal_hash(), approver_id="synthetic-manager",
                        decision=ApprovalDecision.APPROVE, approved_at=T0,
                        expires_at=T0 + timedelta(hours=1), reason=REASON)
    r = gate.commit(release, PolicyContext(vendor_known=True), approval, proposer_id="synthetic-analyst")
    assert_denied(r, ledger, ap, release, "hold has no recorded proposer", writes_before=1)
    assert ap.get_status("INV-SYNTH-STUB") == "ON_HOLD"


def test_case_route_self_release_by_hold_proposer_is_refused(engine):
    client, cases, _, ap = _rig(engine)
    cases._get(HOLD_CASE).proposer_id = "demo-manager"  # the manager proposed the hold
    assert client.post(f"/v1/cases/{HOLD_CASE}/commit").json()["outcome"] == "EXECUTED"
    client.post(f"/v1/cases/{HOLD_CASE}/release", json={"actor_id": "demo-analyst"})
    client.post(f"/v1/cases/{HOLD_CASE}/approvals",
                json=approval_request(client, HOLD_CASE, reason=REASON))
    r = client.post(f"/v1/cases/{HOLD_CASE}/commit").json()
    assert r["outcome"] == "DENIED" and r["reason"] == "approver proposed this action and cannot approve it"
    assert ap.write_count == 1  # the hold only
    assert ap.get_status(cases._get(HOLD_CASE).invoice.invoice_id) == "ON_HOLD"


# f) Approval lifetime 1-1440 minutes in the gate and on the route; bounded identifiers.
LIFETIME = "approval lifetime must be 1 to 1440 minutes"
EXPIRED = "approval expired"


# Each case names the check that must fire; offsets are from the gate clock.
@pytest.mark.parametrize("approved_offset, expires_offset, reason", [
    (timedelta(0), timedelta(minutes=1441), LIFETIME),
    (timedelta(0), timedelta(days=3650), LIFETIME),
    (timedelta(0), timedelta(seconds=30), LIFETIME),
    (timedelta(0), timedelta(0), EXPIRED),
    (timedelta(0), timedelta(minutes=-10), EXPIRED),
    # Negative lifetime that has not expired yet: approved 50 s ahead (inside the 60 s skew), expires in 10 s.
    (timedelta(seconds=50), timedelta(seconds=10), LIFETIME),
], ids=["1441m", "3650d", "30s", "zero", "minus-10m", "negative-not-expired"])
def test_gate_refuses_approval_lifetime_outside_1_to_1440_minutes(engine, approved_offset, expires_offset, reason):
    ap, ledger = APStub(), Ledger()
    now = T0 + timedelta(minutes=4)
    gate = CommitGate(engine, ledger, ap, clock=lambda: now, approvers=frozenset({"synthetic-ap-approver"}))
    p = make_proposal()
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({"PRICE_OVER_TOLERANCE"}))
    approval = Approval(proposal_hash=p.proposal_hash(), approver_id="synthetic-ap-approver",
                        decision=ApprovalDecision.APPROVE, approved_at=now + approved_offset,
                        expires_at=now + expires_offset)
    r = gate.commit(p, ctx, approval, proposer_id="synthetic-analyst")
    assert_denied(r, ledger, ap, p, reason)


def test_gate_accepts_lifetime_of_exactly_1440_minutes(engine):
    ap = APStub()
    gate = CommitGate(engine, Ledger(), ap, clock=lambda: T0, approvers=frozenset({"synthetic-ap-approver"}))
    p = make_proposal()
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({"PRICE_OVER_TOLERANCE"}))
    approval = Approval(proposal_hash=p.proposal_hash(), approver_id="synthetic-ap-approver",
                        decision=ApprovalDecision.APPROVE, approved_at=T0,
                        expires_at=T0 + timedelta(minutes=1440))
    assert gate.commit(p, ctx, approval, proposer_id="synthetic-analyst").outcome is Outcome.EXECUTED


@pytest.mark.parametrize("ttl", [0, 1441, -5])
def test_case_route_refuses_ttl_outside_1_to_1440(engine, ttl):
    client, cases, _, ap = _rig(engine)
    body = approval_request(client, "CASE-CLEAN", reason=REASON, ttl_minutes=ttl)
    assert client.post("/v1/cases/CASE-CLEAN/approvals", json=body).status_code in (403, 422)
    assert cases._get("CASE-CLEAN").approval is None and ap.write_count == 0


@pytest.mark.parametrize("changes", [
    {"approver_id": "x" * 65}, {"approver_id": ""}, {"proposal_hash": "abc"},
    {"proposal_hash": "g" * 64}, {"proposal_hash": "a" * 65},
])
def test_approval_identifiers_have_length_limits(changes):
    values = dict(proposal_hash="a" * 64, approver_id="synthetic-ap-approver",
                  decision=ApprovalDecision.APPROVE, approved_at=T0, expires_at=T0 + timedelta(hours=1))
    with pytest.raises(ValidationError):
        Approval(**{**values, **changes})


# Concurrency stays covered directly on the gate, not only through the case route.
def test_concurrent_gate_commits_write_once(engine):
    ap = APStub()
    gate = CommitGate(engine, Ledger(), ap)
    p = make_proposal(action=Action.HOLD_INVOICE)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: gate.commit(p, PolicyContext(vendor_known=True)).outcome, range(8)))
    assert outcomes.count(Outcome.EXECUTED) == 1
    assert outcomes.count(Outcome.ALREADY_APPLIED) == 7
    assert ap.write_count == 1


# g) An approval cannot claim to be from the future (60 s clock-skew allowance).
@pytest.mark.parametrize("ahead, outcome", [(timedelta(seconds=61), Outcome.DENIED),
                                            (timedelta(days=1), Outcome.DENIED),
                                            (timedelta(seconds=60), Outcome.EXECUTED)])
def test_gate_refuses_approval_dated_after_gate_clock(engine, ahead, outcome):
    ap = APStub()
    gate = CommitGate(engine, Ledger(), ap, clock=lambda: T0, approvers=frozenset({"synthetic-ap-approver"}))
    p = make_proposal()
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset({"PRICE_OVER_TOLERANCE"}))
    approval = Approval(proposal_hash=p.proposal_hash(), approver_id="synthetic-ap-approver",
                        decision=ApprovalDecision.APPROVE, approved_at=T0 + ahead,
                        expires_at=T0 + ahead + timedelta(hours=1))
    r = gate.commit(p, ctx, approval, proposer_id="synthetic-analyst")
    assert r.outcome is outcome
    assert ap.write_count == (1 if outcome is Outcome.EXECUTED else 0)


def test_self_approval_403_uses_the_shared_role_neutral_reason(engine):
    client, cases, _, ap = _rig(engine)
    cases._get("CASE-CLEAN").proposer_id = "demo-manager"
    r = client.post("/v1/cases/CASE-CLEAN/approvals",
                    json=approval_request(client, "CASE-CLEAN", reason=REASON))
    assert r.status_code == 403
    assert r.json()["detail"] == "approver proposed this action and cannot approve it"
    assert cases._get("CASE-CLEAN").approval is None and ap.write_count == 0


def test_case_service_refuses_an_approver_not_on_the_gate_list(engine):
    client, cases, _, ap = _rig(engine)
    cases.ACTORS = {**cases.ACTORS, "demo-auditor": "manager"}  # a manager role, but not a listed approver
    r = client.post("/v1/cases/CASE-CLEAN/approvals",
                    json=approval_request(client, "CASE-CLEAN", actor_id="demo-auditor", reason=REASON))
    assert (r.status_code, r.json()["detail"]) == (403, "approver is not a known approver")
    assert cases._get("CASE-CLEAN").approval is None and ap.write_count == 0
