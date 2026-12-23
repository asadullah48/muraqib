# SYNTHETIC DATA — not real entities, invoices or accounts.
"""Build 2 Part B: near-duplicate invoice and supplier checks in the running app (policy ap-v1.5)."""
from datetime import timedelta
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from muraqib.ap_stub import APStub
from muraqib.api import create_app
from muraqib.case_service import CaseService
from muraqib.commit_gate import CommitGate, Outcome
from muraqib.demo_cases import build_demo_records
from muraqib.ledger import Ledger
from muraqib.matching import InvoiceHeader, near_duplicate_supplier
from muraqib.models import Action as A, DiscrepancyKind as K

from conftest import T0, make_proposal

CASES = {
    "CASE-NEAR-DUP-INVOICE": ({K.NEAR_DUPLICATE_INVOICE}, "INV-SYNTH-0042"),
    "CASE-NEAR-DUP-SUPPLIER": ({K.NEAR_DUPLICATE_SUPPLIER}, "INV-SYNTH-NEAR-DUP-SUPPLIER"),
}


def _records(engine):
    return {r.case_id: r for r in build_demo_records(engine.version)}


@pytest.mark.parametrize("case_id", CASES)
def test_near_duplicate_cases_carry_only_their_finding(engine_v15, case_id):
    kinds, invoice_id = CASES[case_id]
    record = _records(engine_v15)[case_id]
    assert record.match_result.kinds == kinds   # same-vendor history is not double-flagged as a supplier match
    assert record.invoice.invoice_id == invoice_id
    assert record.context.vendor_known is True


def test_supplier_finding_names_the_earlier_invoice(engine_v15):
    [d] = _records(engine_v15)["CASE-NEAR-DUP-SUPPLIER"].match_result.discrepancies
    assert (d.expected, d.actual) == ("INV-SYNTH-GOS-0420", "INV-SYNTH-NEAR-DUP-SUPPLIER")


def test_demo_supplier_names_are_one_supplier_typed_two_ways(engine_v15):
    record = _records(engine_v15)["CASE-NEAR-DUP-SUPPLIER"]
    assert record.vendor_name == "SYNTHETIC Gulf Office Supply Trading"


@pytest.mark.parametrize("other", ["SYNTHETIC Desert Catering FZE", "SYNTHETIC Harbour Marine Services"])
def test_clearly_different_names_with_same_total_and_date_are_not_flagged(other):
    def header(invoice_id, name):
        return InvoiceHeader(invoice_id=invoice_id, supplier_name=name, invoice_date=T0.date(), total=D("1260.00"))
    current = header("INV-SYNTH-2", "SYNTHETIC Gulf Office Supplies LLC")
    assert near_duplicate_supplier(current, [header("INV-SYNTH-1", other)]) == ()


def test_the_other_seven_cases_have_no_near_duplicate_finding(engine_v15):
    near = {K.NEAR_DUPLICATE_INVOICE, K.NEAR_DUPLICATE_SUPPLIER}
    others = [r for cid, r in _records(engine_v15).items() if cid not in CASES]
    assert len(others) == 7
    assert all(not (r.match_result.kinds & near) for r in others)


@pytest.mark.parametrize("case_id", CASES)
@pytest.mark.parametrize("action,outcome,rule,writes", [
    (A.APPROVE_FOR_PAYMENT, Outcome.DENIED, "AP-PAY-EXC-01", 0),
    (A.HOLD_INVOICE, Outcome.EXECUTED, "AP-HOLD-01", 1),
])
def test_payment_is_denied_and_a_hold_is_allowed(engine_v15, case_id, action, outcome, rule, writes):
    record = _records(engine_v15)[case_id]
    ap = APStub()
    p = make_proposal(action=action, amount=str(record.invoice.total), policy_version=engine_v15.version)
    out = CommitGate(engine_v15, Ledger(), ap).commit(p, record.context)
    assert (out.outcome, out.rule_id) == (outcome, rule)
    assert ap.write_count == writes


@pytest.mark.parametrize("case_id", CASES)
def test_the_app_holds_a_near_duplicate_through_the_case_route(engine_v15, case_id):
    ledger, ap = Ledger(), APStub()
    clock = lambda: T0 + timedelta(minutes=5)
    gate = CommitGate(engine_v15, ledger, ap, clock=clock)
    cases = CaseService(build_demo_records(engine_v15.version), gate=gate, ledger=ledger, policy=engine_v15, clock=clock)
    client = TestClient(create_app(gate, ap, cases))
    assert client.get(f"/v1/cases/{case_id}").json()["gateway"]["rule_id"] == "AP-HOLD-01"
    assert client.post(f"/v1/cases/{case_id}/commit").json()["outcome"] == "EXECUTED"
    assert ap.write_count == 1
