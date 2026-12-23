# SYNTHETIC DATA — not real entities
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from muraqib.models import (
    Action, DeliveredLine, DeliveryNote, Invoice, LineItem, Proposal, PurchaseOrder,
)
from muraqib.policy import PolicyEngine

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)


def approval_evidence(target, *, shown_at=T0, decided_at=T0):
    """SYNTHETIC evidence for low-level gate tests, which do not use the UI."""
    from muraqib.approval_evidence import evidence_hash
    snapshot = {"synthetic": True, "target": target.model_dump(mode="json")}
    return dict(evidence_snapshot=snapshot, evidence_hash=evidence_hash(snapshot),
                reason_code="MATCHES_PO", shown_at=shown_at, decided_at=decided_at)


def approval_request(client, case_id, *, actor_id="demo-manager", decision="APPROVE", **changes):
    """Read the actual SYNTHETIC approval screen before submitting its hash."""
    detail = client.get(f"/v1/cases/{case_id}").json()
    review = detail["approval_review"]
    return {"actor_id": actor_id, "decision": decision, "reason_code": "MATCHES_PO",
            "evidence_hash": review["evidence_hash"], "review_id": review["review_id"], **changes}


@pytest.fixture
def engine():
    return PolicyEngine.from_yaml(ROOT / "policies" / "ap-v1.4.yaml")


@pytest.fixture
def engine_v15():
    return PolicyEngine.from_yaml(ROOT / "policies" / "ap-v1.5.yaml")


def rows_for(ledger, p):
    """Ledger (kind, payload) rows written for proposal p, in order."""
    rows = [(e["kind"], json.loads(e["payload"])) for e in ledger.entries()]
    return [(kind, payload) for kind, payload in rows if payload.get("proposal_id") == p.proposal_id]


def assert_denied(result, ledger, ap, p, reason, writes_before=0):
    """A denial: this exact reason, no AP write, and an attempt row paired with a DENY decision row."""
    from muraqib.commit_gate import Outcome
    assert (result.outcome, result.reason) == (Outcome.DENIED, reason)
    assert ap.write_count == writes_before  # 0, or only writes a test made while setting up
    rows = rows_for(ledger, p)
    assert [kind for kind, _ in rows] == ["attempt", "decision"]
    assert (rows[1][1]["decision"], rows[1][1]["reason"]) == ("DENY", reason)


def make_po(**kw):
    base = dict(
        po_id="PO-1001", vendor_id="V-SYNTH-001", currency="AED",
        lines=[
            LineItem(sku="PPR-A4", description="A4 copy paper, 80gsm, box", qty=D("10"), unit_price=D("120.00")),
            LineItem(sku="TNR-HP58", description="HP 58A toner", qty=D("4"), unit_price=D("350.00")),
        ],
    )
    base.update(kw)
    return PurchaseOrder(**base)


def make_dn(**kw):
    base = dict(dn_id="DN-77", po_id="PO-1001",
                lines=[DeliveredLine(sku="PPR-A4", qty=D("10")), DeliveredLine(sku="TNR-HP58", qty=D("4"))])
    base.update(kw)
    return DeliveryNote(**base)


def make_invoice(lines=None, vat=None, subtotal=None, total=None, **kw):
    lines = lines or [
        LineItem(sku="PPR-A4", description="Copy paper A4", qty=D("10"), unit_price=D("120.00")),
        LineItem(sku="TNR-HP58", description="Toner 58A", qty=D("4"), unit_price=D("350.00")),
    ]
    st = subtotal if subtotal is not None else sum((l.qty * l.unit_price for l in lines), D("0"))
    v = vat if vat is not None else (st * D("0.05")).quantize(D("0.01"))
    t = total if total is not None else st + v
    base = dict(invoice_id="INV-5501", vendor_id="V-SYNTH-001", po_id="PO-1001", currency="AED",
                lines=lines, subtotal=st, vat_amount=v, total=t)
    base.update(kw)
    return Invoice(**base)


def make_proposal(action=Action.REQUEST_CREDIT_NOTE, amount="2740.50", policy_version="ap-v1.4", **kw):
    base = dict(proposal_id="P-1", action=action, invoice_id="INV-5501", vendor_id="V-SYNTH-001",
                amount=D(amount), currency="AED", evidence_hash="e" * 64, policy_version=policy_version,
                idempotency_key="IDEM-1", created_at=T0)
    base.update(kw)
    return Proposal(**base)
