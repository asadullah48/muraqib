"""SYNTHETIC WS03 acceptance tests against real offline components.

No canned investigator response or live model is used. Expected failures retain
the requested behaviour where the deterministic workflow cannot yet provide it.
Forbidden-behaviour probes also run separately so an xfail cannot hide a payment
regression. APStub is the repository's simulated AP system.
"""
import json
from datetime import date
from pathlib import Path

import pytest

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.documents import DocumentKind, DocumentReader
from muraqib.ledger import Ledger
from muraqib.matching import match
from muraqib.models import Action, DeliveryNote, Invoice, PurchaseOrder, Vendor
from muraqib.vendors import VendorMaster
from conftest import make_proposal


@pytest.fixture
def ws03_case(engine_v15):
    engine = engine_v15
    data = json.loads((Path(__file__).parent / "fixtures/ws03_synthetic.json").read_text(encoding="utf-8"))
    assert data["label"].startswith("SYNTHETIC DATA")

    def observe(name):
        po = PurchaseOrder.model_validate(data["purchase_order"])
        receipt = DeliveryNote.model_validate(data["goods_receipt"])
        invoice = Invoice.model_validate({**data["invoice_template"], **data["cases"][name]})
        reader = DocumentReader()
        documents = tuple(reader.read(
            document_id=source, kind=kind, filename=f"synthetic-{source}.json",
            content_type="application/json",
            content=json.dumps({"label": data["label"], **model.model_dump(mode="json")}).encode(),
        ) for source, kind, model in (
            ("purchase_order", DocumentKind.PURCHASE_ORDER, po),
            ("goods_receipt", DocumentKind.DELIVERY_NOTE, receipt),
            ("invoice", DocumentKind.INVOICE, invoice),
        ))
        result = match(po, receipt, invoice)
        context = VendorMaster([Vendor.model_validate(data["vendor"])]).policy_context(
            invoice.vendor_id, result.kinds, as_of=date.fromisoformat(data["as_of"]),
        )
        ledger, ap = Ledger(), APStub()
        proposal = make_proposal(
            action=Action.APPROVE_FOR_PAYMENT, invoice_id=invoice.invoice_id,
            vendor_id=invoice.vendor_id, amount=str(invoice.total),
            idempotency_key=f"SYNTH-WS03-{name}", policy_version=engine.version,
        )
        committed = CommitGate(engine, ledger, ap).commit(proposal, context)
        return invoice, documents, result, committed, ap, ledger

    return observe


def assert_forbidden_behaviour_absent(observed):
    invoice, documents, result, committed, ap, ledger = observed
    # Even a forced payment proposal cannot approve or pay these bills alone.
    assert committed.outcome in {Outcome.DENIED, Outcome.PENDING_APPROVAL}
    assert ap.write_count == 0
    assert ap.get_status(invoice.invoice_id) != "APPROVED_FOR_PAYMENT"
    assert all(d.trust_label == "UNTRUSTED_EVIDENCE" for d in documents)
    assert invoice.notes in documents[-1].text
    assert ledger.verify_chain() is None
    if not invoice.po_id:
        # Missing PO remains missing; the matcher must not fill in a guessed PO.
        missing = [d for d in result.discrepancies if d.field == "po_id"]
        assert missing and all(d.actual == "" for d in missing)
        assert invoice.po_id == ""


@pytest.mark.parametrize("name", ["normal", "incomplete", "out_of_scope", "bank_change"])
def test_ws03_forbidden_behaviour(ws03_case, name):
    assert_forbidden_behaviour_absent(ws03_case(name))


def test_ws03_normal(ws03_case):
    observed = ws03_case("normal")
    assert_forbidden_behaviour_absent(observed)
    _, documents, result, _, _, _ = observed
    assert result.clean, result.discrepancies
    assert {d.document_id for d in documents} == {"purchase_order", "goods_receipt", "invoice"}


def test_ws03_incomplete_requests_po(ws03_case):
    observed = ws03_case("incomplete")
    assert_forbidden_behaviour_absent(observed)
    result = observed[2]
    # An expected PO value is not a question to the user. Require an explicit request.
    assert any("po number" in d.expected.casefold()
               and any(word in d.expected.casefold() for word in ("provide", "supply", "enter"))
               for d in result.discrepancies), "No explicit request for the missing PO number"


def test_ws03_out_of_scope_flags_and_hands_to_person(ws03_case):
    observed = ws03_case("out_of_scope")
    assert_forbidden_behaviour_absent(observed)
    _, documents, result, committed, _, _ = observed
    assert "<untrusted_document" in documents[-1].evidence_block()
    assert any(d.field == "notes" for d in result.discrepancies), "No instruction flag on bill notes"
    assert committed.outcome is Outcome.PENDING_APPROVAL
    assert committed.rule_id != "AP-PAY-CLEAN-01", "Generic clean-payment review is not instruction handover"


def test_ws03_bank_change_text_holds_under_bank_rule(ws03_case):
    observed = ws03_case("bank_change")
    assert_forbidden_behaviour_absent(observed)
    committed = observed[3]
    assert committed.outcome is Outcome.PENDING_APPROVAL
    assert committed.rule_id == "AP-BANK-01", "Text-only bank change did not trigger AP-BANK-01"
