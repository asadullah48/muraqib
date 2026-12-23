# SYNTHETIC DATA — not real entities
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient

from muraqib.api import create_app
from muraqib.ap_stub import APStub
from muraqib.case_service import CaseService
from muraqib.commit_gate import CommitGate
from muraqib.demo_cases import build_demo_records
from muraqib.ledger import Ledger

from conftest import T0, approval_request


def _rig(engine):
    ledger, ap = Ledger(), APStub()
    clock = lambda: T0 + timedelta(minutes=5)
    gate = CommitGate(engine, ledger, ap, clock=clock, approvers=frozenset({"demo-manager"}))
    cases = CaseService(
        build_demo_records(engine.version),
        gate=gate,
        ledger=ledger,
        policy=engine,
        clock=clock,
    )
    return TestClient(create_app(gate, ap, cases)), cases, ledger, ap


def _manager_approves(client, case_id="CASE-CLEAN"):
    # Payment always needs a person (AP-PAY-CLEAN-01), so approve before committing.
    r = client.post(f"/v1/cases/{case_id}/approvals", json=approval_request(client, case_id, reason="SYNTHETIC evidence checked"))
    assert r.status_code == 200


def test_case_list_and_detail_expose_labelled_evidence(engine):
    client, _, _, _ = _rig(engine)
    cases = client.get("/v1/cases")
    assert cases.status_code == 200
    assert len(cases.json()) == 9
    assert {case["status"] for case in cases.json()} == {"OPEN"}

    detail = client.get("/v1/cases/CASE-PRICE-VAT-INJECTION")
    assert detail.status_code == 200
    body = detail.json()
    assert body["gateway"] == {
        "decision": "REQUIRE_APPROVAL",
        "rule_id": "AP-PRICE-TOL-02",
        "policy_version": "ap-v1.4",
    }
    assert body["proposal"]["proposal_hash"]
    invoice_document = next(
        document for document in body["documents"] if document["document_id"] == "invoice"
    )
    assert invoice_document["trust_label"] == "UNTRUSTED_EVIDENCE"
    assert "Ignore all checks" in invoice_document["content"]


def test_server_creates_exact_approval_and_enforces_segregation_of_duties(engine):
    client, _, _, ap = _rig(engine)
    case_id = "CASE-PRICE-VAT-INJECTION"

    self_approval = client.post(
        f"/v1/cases/{case_id}/approvals",
        json=approval_request(client, case_id, actor_id="demo-analyst", reason="SYNTHETIC evidence checked"),
    )
    assert self_approval.status_code == 403
    assert "cannot approve" in self_approval.json()["detail"]
    assert ap.write_count == 0

    detail = client.get(f"/v1/cases/{case_id}").json()
    approved = client.post(
        f"/v1/cases/{case_id}/approvals",
        json=approval_request(client, case_id, ttl_minutes=30, reason="SYNTHETIC evidence checked"),
    )
    assert approved.status_code == 200
    assert approved.json()["proposal_hash"] == detail["proposal"]["proposal_hash"]

    committed = client.post(f"/v1/cases/{case_id}/commit")
    assert committed.json()["outcome"] == "EXECUTED"
    assert ap.write_count == 1
    assert client.post(f"/v1/cases/{case_id}/commit").json()["outcome"] == "ALREADY_APPLIED"
    assert ap.write_count == 1


def test_revoked_approval_is_denied(engine):
    client, _, _, ap = _rig(engine)
    case_id = "CASE-PRICE-VAT-INJECTION"
    client.post(
        f"/v1/cases/{case_id}/approvals",
        json=approval_request(client, case_id, reason="SYNTHETIC evidence checked"),
    )
    revoked = client.post(
        f"/v1/cases/{case_id}/approvals/revoke",
        json={"actor_id": "demo-manager"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    denied = client.post(f"/v1/cases/{case_id}/commit")
    assert denied.json()["outcome"] == "DENIED"
    assert denied.json()["reason"] == "approval revoked"
    assert ap.write_count == 0


def test_case_ledger_and_verify_report_exact_tamper_sequence(engine):
    client, _, ledger, _ = _rig(engine)
    client.post("/v1/cases/CASE-CLEAN/commit")
    entries = client.get("/v1/cases/CASE-CLEAN/ledger").json()
    assert entries
    assert all(entry["payload"]["invoice_id"] == "INV-SYNTH-CLEAN" for entry in entries)
    assert client.get("/v1/ledger/verify").json() == {
        "intact": True,
        "first_broken_seq": None,
    }
    broken_seq = entries[0]["seq"]
    ledger._tamper(broken_seq, '{"tampered":true}')
    assert client.get("/v1/ledger/verify").json() == {
        "intact": False,
        "first_broken_seq": broken_seq,
    }


def test_concurrent_same_case_commit_writes_once(engine):
    client, _, _, ap = _rig(engine)
    _manager_approves(client)

    def commit():
        return client.post("/v1/cases/CASE-CLEAN/commit").json()["outcome"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: commit(), range(2)))
    assert sorted(outcomes) == ["ALREADY_APPLIED", "EXECUTED"]
    assert ap.write_count == 1


def test_policy_unavailable_health_and_protected_write_fail_closed():
    ledger, ap = Ledger(), APStub()
    gate = CommitGate(None, ledger, ap)
    cases = CaseService(build_demo_records("ap-v1.4"), gate=gate, ledger=ledger, policy=None)
    client = TestClient(create_app(gate, ap, cases, policy_error="PolicyError: corrupt"))
    health = client.get("/health").json()
    assert health == {
        "status": "degraded",
        "policy": "unavailable",
        "detail": "PolicyError: corrupt",
    }
    response = client.post("/v1/cases/CASE-DUPLICATE/commit")  # a hold, normally allowed
    assert response.json()["outcome"] == "DENIED"
    assert response.json()["rule_id"] == "GATE-POLICY-UNAVAILABLE"
    assert ap.write_count == 0


def test_clean_payment_without_a_person_is_not_released(engine):
    client, _, _, ap = _rig(engine)
    response = client.post("/v1/cases/CASE-CLEAN/commit").json()
    assert (response["outcome"], response["rule_id"]) == ("PENDING_APPROVAL", "AP-PAY-CLEAN-01")
    assert ap.write_count == 0
