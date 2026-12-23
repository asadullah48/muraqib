"""SYNTHETIC DATA - not real suppliers or invoices."""
import json
from datetime import date

from muraqib.ap_stub import APStub
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.ledger import Ledger
from muraqib.matching import InvoiceHeader
from muraqib.models import Action, PolicyContext
from conftest import make_proposal


def test_supplier_hold_audits_both_invoice_ids_and_blocks_payment(engine):
    from muraqib.supplier_review import review_supplier_duplicates

    prior = InvoiceHeader(invoice_id="INV-SYNTH-100", supplier_name="Al Noor Trading LLC",
                          invoice_date=date(2026, 11, 2), total="1260.00")
    current = InvoiceHeader(invoice_id="INV-SYNTH-200", supplier_name="Al Nour Trading LLC",
                            invoice_date=date(2026, 11, 9), total="1260.00")
    ledger, ap = Ledger(), APStub()
    review = review_supplier_duplicates(current, [prior], ledger=ledger)
    assert review.decision == "HOLD"
    assert review.reason_code == "NEAR_DUPLICATE_SUPPLIER"
    audit = json.loads(ledger.entries()[0]["payload"])
    assert audit["decision"] == "HOLD"
    assert audit["reason_code"] == "NEAR_DUPLICATE_SUPPLIER"
    assert audit["invoice_id"] == current.invoice_id
    assert audit["related_invoice_ids"] == [prior.invoice_id]
    context = PolicyContext(vendor_known=True,
                            discrepancy_kinds=frozenset(d.kind for d in review.discrepancies))
    gate = CommitGate(engine, ledger, ap)
    pay = make_proposal(action=Action.APPROVE_FOR_PAYMENT, invoice_id=current.invoice_id,
                        amount="1260.00", idempotency_key="SYNTH-PAY")
    assert gate.commit(pay, context).outcome is Outcome.DENIED
    assert ap.write_count == 0
    hold = make_proposal(action=Action.HOLD_INVOICE, invoice_id=current.invoice_id,
                         amount="1260.00", idempotency_key="SYNTH-HOLD")
    committed = gate.commit(hold, context)
    assert (committed.outcome, committed.ap_status) == (Outcome.EXECUTED, "ON_HOLD")
    assert ledger.verify_chain() is None
