# SYNTHETIC DATA — not real entities
from muraqib.demo_cases import build_demo_records
from muraqib.models import Decision as Dn


def _decide(engine, records, case_id):
    record = {r.case_id: r for r in records}[case_id]
    gd = engine.decide(record.proposal, record.context)
    return record, (gd.decision, gd.rule_id)


def test_existing_cases_keep_their_outcomes(engine):
    records = build_demo_records(engine.version)
    assert _decide(engine, records, "CASE-CLEAN")[1] == (Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01")
    assert _decide(engine, records, "CASE-PRICE-VAT-INJECTION")[1] == (Dn.REQUIRE_APPROVAL, "AP-PRICE-TOL-02")
    assert _decide(engine, records, "CASE-DUPLICATE")[1] == (Dn.ALLOW, "AP-HOLD-01")
    assert _decide(engine, records, "CASE-QUANTITY")[1] == (Dn.REQUIRE_APPROVAL, "AP-QTY-01")


def test_vendor_known_comes_from_the_vendor_master(engine):
    record, outcome = _decide(engine, build_demo_records(engine.version), "CASE-CLEAN")
    assert record.context.vendor_known is True
    assert record.vendor_name == "Vendor-A LLC"


def test_unknown_vendor_case_is_denied(engine):
    record, outcome = _decide(engine, build_demo_records(engine.version), "CASE-UNKNOWN-VENDOR")
    assert record.context.vendor_known is False
    assert record.match_result.clean   # the documents agree; only the vendor is unknown
    assert outcome == (Dn.DENY, "AP-VENDOR-01")


def test_recent_bank_change_case_requires_approval(engine):
    record, outcome = _decide(engine, build_demo_records(engine.version), "CASE-BANK-CHANGE")
    assert record.context.vendor_known is True
    assert record.context.bank_changed_recently is True
    assert record.match_result.clean
    assert outcome == (Dn.REQUIRE_APPROVAL, "AP-BANK-01")


def test_bank_change_window_is_configurable(engine):
    # The synthetic change is 10 days before the demo date; a 5-day window excludes it.
    records = build_demo_records(engine.version, bank_change_window_days=5)
    record, outcome = _decide(engine, records, "CASE-BANK-CHANGE")
    assert record.context.bank_changed_recently is False
    assert outcome == (Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01")


def test_below_po_case_requires_approval_to_hold(engine):
    record, outcome = _decide(engine, build_demo_records(engine.version), "CASE-BELOW-PO")
    assert {d.kind.value for d in record.match_result.discrepancies} == {"PRICE_UNDER_PO"}
    assert outcome == (Dn.REQUIRE_APPROVAL, "AP-PRICE-UNDER-01")
