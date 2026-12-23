"""SYNTHETIC DATA - approval evidence, reasons and stale-review protection."""
import hashlib
import json
from datetime import timedelta
from decimal import Decimal

import pytest

from muraqib.matching import MatchResult
from muraqib.models import Discrepancy, DiscrepancyKind
from conftest import T0, approval_request
from test_case_api import _rig

CASE = "CASE-CLEAN"


def test_snapshot_saved_with_stable_sorted_json_hash_and_server_timestamps(engine):
    client, cases, ledger, _ = _rig(engine)
    shown = client.get(f"/v1/cases/{CASE}").json()
    review = shown["approval_review"]
    snapshot = review["evidence_snapshot"]
    expected_hash = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert review["evidence_hash"] == expected_hash
    assert snapshot["invoice_id"] == shown["invoice_id"]
    for key in ("vendor", "amount", "currency", "purchase_order", "invoice", "gateway", "discrepancies"):
        assert snapshot[key] == shown[key]
    cases.clock = lambda: T0 + timedelta(minutes=6)
    refreshed = client.get(f"/v1/cases/{CASE}").json()["approval_review"]
    assert refreshed["evidence_hash"] == review["evidence_hash"]
    assert refreshed["shown_at"] != review["shown_at"]
    payload = dict(actor_id="demo-manager", decision="APPROVE", reason_code="MATCHES_PO",
                   evidence_hash=expected_hash, review_id=review["review_id"])
    response = client.post(f"/v1/cases/{CASE}/approvals", json=payload)
    assert response.status_code == 200
    saved = response.json()
    assert saved["evidence_snapshot"] == snapshot
    assert saved["evidence_hash"] == expected_hash
    assert saved["reason_code"] == "MATCHES_PO"
    assert saved["shown_at"] == review["shown_at"]
    assert saved["decided_at"] == (T0 + timedelta(minutes=6)).isoformat().replace("+00:00", "Z")
    audit = json.loads(ledger.entries()[-1]["payload"])
    for key in ("evidence_snapshot", "evidence_hash", "reason_code", "reason_note", "shown_at", "decided_at"):
        assert audit[key] == saved[key]
    # Reusing a consumed review cannot silently create another approval.
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 409
    assert ledger.verify_chain() is None


@pytest.mark.parametrize("missing", ["reason_code", "evidence_hash", "review_id"])
def test_missing_approval_fields_are_rejected(engine, missing):
    client, _, ledger, ap = _rig(engine)
    payload = approval_request(client, CASE)
    del payload[missing]
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 422
    assert ledger.entries() == [] and ap.write_count == 0


def test_reason_only_approval_body_is_rejected_and_writes_nothing(engine):
    client, cases, ledger, ap = _rig(engine)
    body = {"actor_id": "demo-manager", "decision": "APPROVE", "reason": "SYNTHETIC evidence checked"}
    response = client.post(f"/v1/cases/{CASE}/approvals", json=body)
    assert response.status_code == 422
    assert "approval needs reviewed evidence" in json.dumps(response.json())
    assert cases._get(CASE).approval is None
    assert ledger.entries() == [] and ap.write_count == 0
    assert client.post(f"/v1/cases/{CASE}/commit").json()["outcome"] == "PENDING_APPROVAL"
    assert ap.write_count == 0


@pytest.mark.parametrize("note", [None, "", "   "])
def test_other_without_reason_note_is_rejected(engine, note):
    client, _, ledger, ap = _rig(engine)
    payload = approval_request(client, CASE, reason_code="OTHER", reason_note=note)
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 422
    assert ledger.entries() == [] and ap.write_count == 0


def test_other_with_note_is_saved(engine):
    client, _, _, _ = _rig(engine)
    payload = approval_request(client, CASE, reason_code="OTHER", reason_note="SYNTHETIC offline check")
    response = client.post(f"/v1/cases/{CASE}/approvals", json=payload)
    assert response.status_code == 200
    assert response.json()["reason_note"] == "SYNTHETIC offline check"


@pytest.mark.parametrize("change", ["invoice_id", "vendor", "amount", "po_line", "flags", "rule", "document", "recommendation"])
def test_stale_evidence_requires_review_again(engine, change):
    client, cases, ledger, ap = _rig(engine)
    payload = approval_request(client, CASE)
    record = cases._get(CASE)
    if change == "invoice_id":
        record.invoice = record.invoice.model_copy(update={"invoice_id": "INV-SYNTH-CHANGED"})
    elif change == "vendor":
        record.vendor_name = "SYNTHETIC changed vendor"
    elif change == "amount":
        record.invoice = record.invoice.model_copy(update={"total": record.invoice.total + 1})
    elif change == "po_line":
        record.purchase_order = record.purchase_order.model_copy(update={"lines": [
            record.purchase_order.lines[0].model_copy(update={"qty": Decimal("99")})]})
    elif change == "flags":
        record.match_result = MatchResult(unmapped_invoice_skus=(), discrepancies=(
            Discrepancy(kind=DiscrepancyKind.TOTAL_MISMATCH, field="total", expected="1260", actual="1261"),))
    elif change == "rule":
        record.context = record.context.model_copy(update={"bank_changed_recently": True})
    elif change == "document":
        record.documents = (record.documents[0].model_copy(update={"text": "SYNTHETIC changed evidence"}),)
    else:
        record.recommendation = record.recommendation.model_copy(update={"rationale": "SYNTHETIC changed rationale"})
    response = client.post(f"/v1/cases/{CASE}/approvals", json=payload)
    assert response.status_code == 409
    assert "review" in response.json()["detail"]
    assert record.approval is None
    assert ledger.entries() == [] and ap.write_count == 0


@pytest.mark.parametrize("change", [{"evidence_hash": "f" * 64}, {"review_id": "SYNTHETIC-UNKNOWN-REVIEW"}])
def test_forged_evidence_or_review_is_rejected(engine, change):
    client, _, ledger, ap = _rig(engine)
    payload = approval_request(client, CASE, **change)
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 409
    assert ledger.entries() == [] and ap.write_count == 0


def test_expired_review_is_rejected(engine):
    client, cases, _, ap = _rig(engine)
    payload = approval_request(client, CASE)
    cases.clock = lambda: T0 + timedelta(minutes=21)
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 409
    assert ap.write_count == 0


def test_changed_evidence_after_approval_blocks_commit_and_preserves_audit(engine):
    client, cases, ledger, ap = _rig(engine)
    payload = approval_request(client, CASE)
    assert client.post(f"/v1/cases/{CASE}/approvals", json=payload).status_code == 200
    before = ledger.entries()
    cases._get(CASE).vendor_name = "SYNTHETIC changed after approval"
    response = client.post(f"/v1/cases/{CASE}/commit").json()
    assert (response["outcome"], response["rule_id"]) == ("DENIED", "GATE-STALE-EVIDENCE")
    assert ledger.entries()[:len(before)] == before
    assert ledger.entries()[-1]["kind"] == "approval_stale"
    assert ap.write_count == 0 and ledger.verify_chain() is None


def test_legacy_audit_rows_are_not_migrated_or_rewritten(engine):
    client, _, ledger, _ = _rig(engine)
    ledger.append("approval", {"invoice_id": "INV-SYNTH-LEGACY", "approver_id": "synthetic-manager",
                               "decision": "APPROVE"})
    before = ledger.entries()
    assert client.post(f"/v1/cases/{CASE}/approvals", json=approval_request(client, CASE)).status_code == 200
    assert ledger.entries()[:len(before)] == before
    assert ledger.verify_chain() is None


def test_stale_case_approval_has_no_generic_route_and_is_denied_on_case_commit(engine):
    client, cases, ledger, ap = _rig(engine)
    saved = client.post(f"/v1/cases/{CASE}/approvals", json=approval_request(client, CASE)).json()
    record = cases._get(CASE)
    record.vendor_name = "SYNTHETIC evidence changed after approval"
    before = ledger.entries()
    # (1) The generic route that once took a caller-built approval no longer exists.
    generic = client.post("/v1/actions/commit", json={
        "proposal": record.proposal.model_dump(mode="json"),
        "context": record.context.model_dump(mode="json"), "approval": saved,
    })
    assert generic.status_code == 404
    assert ledger.entries() == before and ap.write_count == 0
    # (2) The same stale approval, through the only commit path, is refused and audited.
    response = client.post(f"/v1/cases/{CASE}/commit").json()
    assert (response["outcome"], response["rule_id"]) == ("DENIED", "GATE-STALE-EVIDENCE")
    stale = ledger.entries()[-1]
    assert stale["kind"] == "approval_stale"
    assert json.loads(stale["payload"])["evidence_hash"] == saved["evidence_hash"]
    assert ledger.entries()[:len(before)] == before
    assert ap.write_count == 0 and ledger.verify_chain() is None
