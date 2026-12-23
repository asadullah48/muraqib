"""Decision table. Expected results are written by hand here, independently of
the YAML, so a YAML edit that changes behaviour fails a test."""
from decimal import Decimal as D

import pytest

from muraqib.models import Action as A, Decision as Dn, DiscrepancyKind as K, PolicyContext
from muraqib.policy import PolicyEngine, PolicyError

from conftest import make_proposal

CASES = [
    # (action, amount, vendor_known, kinds, expected decision, expected rule)
    (A.RELEASE_HOLD, "100.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-RELEASE-01"),
    (A.RELEASE_HOLD, "100.00", False, set(), Dn.DENY, "AP-VENDOR-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", False, set(), Dn.DENY, "AP-VENDOR-01"),
    (A.HOLD_INVOICE, "100.00", False, set(), Dn.DENY, "AP-VENDOR-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.DUPLICATE_INVOICE}, Dn.DENY, "AP-DUP-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.VAT_MISMATCH}, Dn.DENY, "AP-PAY-EXC-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.UNMAPPED_LINE}, Dn.DENY, "AP-PAY-EXC-01"),
    (A.REQUEST_CREDIT_NOTE, "2740.50", True, {K.PRICE_OVER_TOLERANCE, K.VAT_MISMATCH}, Dn.REQUIRE_APPROVAL, "AP-PRICE-TOL-02"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, {K.TOTAL_MISMATCH}, Dn.REQUIRE_APPROVAL, "AP-PRICE-TOL-02"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, {K.QTY_EXCEEDS_DELIVERED}, Dn.REQUIRE_APPROVAL, "AP-QTY-01"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, set(), Dn.DENY, "AP-CN-CLEAN-01"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, {K.UNMAPPED_LINE}, Dn.DENY, "DEFAULT-DENY"),
    # Clean and under the limit still needs a person: the agent never releases payment.
    (A.APPROVE_FOR_PAYMENT, "100.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01"),
    (A.APPROVE_FOR_PAYMENT, "5000.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01"),  # boundary: lte
    (A.APPROVE_FOR_PAYMENT, "5000.01", True, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-LIMIT-01"),
    (A.HOLD_INVOICE, "99999.00", True, {K.VAT_MISMATCH}, Dn.ALLOW, "AP-HOLD-01"),
    # Below-PO price: a person must confirm the hold; paying or a credit note stays denied.
    (A.HOLD_INVOICE, "100.00", True, {K.PRICE_UNDER_PO}, Dn.REQUIRE_APPROVAL, "AP-PRICE-UNDER-01"),
    (A.HOLD_INVOICE, "100.00", True, {K.PRICE_UNDER_PO, K.VAT_MISMATCH}, Dn.REQUIRE_APPROVAL, "AP-PRICE-UNDER-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.PRICE_UNDER_PO}, Dn.DENY, "AP-PAY-EXC-01"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, {K.PRICE_UNDER_PO}, Dn.DENY, "DEFAULT-DENY"),
    (A.HOLD_INVOICE, "100.00", False, {K.PRICE_UNDER_PO}, Dn.DENY, "AP-VENDOR-01"),
]


@pytest.mark.parametrize("action,amount,known,kinds,exp,rule", CASES)
def test_decision_table(engine, action, amount, known, kinds, exp, rule):
    p = make_proposal(action=action, amount=amount)
    gd = engine.decide(p, PolicyContext(vendor_known=known, discrepancy_kinds=frozenset(kinds)))
    assert (gd.decision, gd.rule_id, gd.policy_version) == (exp, rule, "ap-v1.4")


BANK_CASES = [
    # Recent bank-detail change: (action, amount, vendor_known, kinds, expected decision, expected rule)
    (A.APPROVE_FOR_PAYMENT, "100.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-BANK-01"),    # beats AP-PAY-CLEAN-01
    (A.APPROVE_FOR_PAYMENT, "9000.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-BANK-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.VAT_MISMATCH}, Dn.DENY, "AP-PAY-EXC-01"),  # deny still wins
    (A.APPROVE_FOR_PAYMENT, "100.00", True, {K.DUPLICATE_INVOICE}, Dn.DENY, "AP-DUP-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", False, set(), Dn.DENY, "AP-VENDOR-01"),
    (A.REQUEST_CREDIT_NOTE, "100.00", True, {K.PRICE_OVER_TOLERANCE}, Dn.REQUIRE_APPROVAL, "AP-PRICE-TOL-02"),
    (A.HOLD_INVOICE, "100.00", True, set(), Dn.ALLOW, "AP-HOLD-01"),
]


@pytest.mark.parametrize("action,amount,known,kinds,exp,rule", BANK_CASES)
def test_decision_table_recent_bank_change(engine, action, amount, known, kinds, exp, rule):
    p = make_proposal(action=action, amount=amount)
    ctx = PolicyContext(vendor_known=known, discrepancy_kinds=frozenset(kinds), bank_changed_recently=True)
    gd = engine.decide(p, ctx)
    assert (gd.decision, gd.rule_id, gd.policy_version) == (exp, rule, "ap-v1.4")


AUTO_CASES = [
    # Organisation auto_approve_limit set: (action, amount, limit, bank_changed, kinds, expected, rule)
    (A.APPROVE_FOR_PAYMENT, "1260.00", "2000.00", False, set(), Dn.ALLOW, "AP-PAY-AUTO-01"),
    (A.APPROVE_FOR_PAYMENT, "2000.00", "2000.00", False, set(), Dn.ALLOW, "AP-PAY-AUTO-01"),   # at the limit
    (A.APPROVE_FOR_PAYMENT, "2000.01", "2000.00", False, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", "0", False, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-CLEAN-01"),
    # AED 5,000 stays a hard ceiling even if the organisation sets a higher limit.
    (A.APPROVE_FOR_PAYMENT, "7000.00", "10000.00", False, set(), Dn.REQUIRE_APPROVAL, "AP-PAY-LIMIT-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", "2000.00", True, set(), Dn.REQUIRE_APPROVAL, "AP-BANK-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", "2000.00", False, {K.VAT_MISMATCH}, Dn.DENY, "AP-PAY-EXC-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", "2000.00", False, {K.PRICE_UNDER_PO}, Dn.DENY, "AP-PAY-EXC-01"),
    (A.APPROVE_FOR_PAYMENT, "100.00", "2000.00", False, {K.DUPLICATE_INVOICE}, Dn.DENY, "AP-DUP-01"),
    (A.HOLD_INVOICE, "100.00", "2000.00", False, {K.PRICE_UNDER_PO}, Dn.REQUIRE_APPROVAL, "AP-PRICE-UNDER-01"),
]


NONPOS_AMOUNTS = ["0.00", "-0.01", "-250.00"]


@pytest.mark.parametrize("amount", NONPOS_AMOUNTS)
@pytest.mark.parametrize("limit", [None, D("2000.00")], ids=["no-limit", "limit-set"])
def test_zero_or_negative_payment_is_never_paid(engine, amount, limit):
    gd = engine.decide(make_proposal(action=A.APPROVE_FOR_PAYMENT, amount=amount),
                       PolicyContext(vendor_known=True), limit)
    assert (gd.decision, gd.rule_id) == (Dn.DENY, "AP-PAY-NONPOS-01")


def test_smallest_positive_payment_under_the_limit_is_still_allowed(engine):
    gd = engine.decide(make_proposal(action=A.APPROVE_FOR_PAYMENT, amount="0.01"),
                       PolicyContext(vendor_known=True), D("2000.00"))
    assert (gd.decision, gd.rule_id) == (Dn.ALLOW, "AP-PAY-AUTO-01")


@pytest.mark.parametrize("action,amount,limit,bank,kinds,exp,rule", AUTO_CASES)
def test_decision_table_with_auto_approve_limit(engine, action, amount, limit, bank, kinds, exp, rule):
    ctx = PolicyContext(vendor_known=True, discrepancy_kinds=frozenset(kinds), bank_changed_recently=bank)
    gd = engine.decide(make_proposal(action=action, amount=amount), ctx, D(limit))
    assert (gd.decision, gd.rule_id) == (exp, rule)


@pytest.mark.parametrize("action", list(A))
@pytest.mark.parametrize("kinds", [set(), {K.PRICE_UNDER_PO}, {K.DUPLICATE_INVOICE}, {K.VAT_MISMATCH}])
@pytest.mark.parametrize("bank_changed", [False, True])
@pytest.mark.parametrize("limit", [None, D("99999.00")])
def test_unknown_vendor_denies_every_action_including_hold(engine, action, kinds, bank_changed, limit):
    ctx = PolicyContext(vendor_known=False, discrepancy_kinds=frozenset(kinds), bank_changed_recently=bank_changed)
    gd = engine.decide(make_proposal(action=action, amount="100.00"), ctx, limit)
    assert (gd.decision, gd.rule_id) == (Dn.DENY, "AP-VENDOR-01")


def _payment_actions(rule):
    a = rule.when.get("action")
    return a if isinstance(a, list) else [a]


def test_payment_is_only_ever_allowed_through_the_org_limit(engine):
    # Any ALLOW that can match a payment (or any action) must require the org limit.
    risky = [r.id for r in engine.rules if r.decision is Dn.ALLOW
             and (None in _payment_actions(r) or A.APPROVE_FOR_PAYMENT.value in _payment_actions(r))
             and r.when.get("within_auto_approve_limit") is not True]
    assert risky == []


def test_limit_cannot_be_smuggled_in_through_the_context():
    with pytest.raises(ValueError):
        PolicyContext(vendor_known=True, auto_approve_limit="99999.00")


def test_bank_condition_defaults_to_not_recent(engine):
    gd = engine.decide(make_proposal(action=A.APPROVE_FOR_PAYMENT, amount="100.00"),
                       PolicyContext(vendor_known=True))
    assert gd.rule_id == "AP-PAY-CLEAN-01"


def test_every_rule_is_exercised(engine):
    used = {c[5] for c in CASES} | {c[5] for c in BANK_CASES} | {c[6] for c in AUTO_CASES} | {"AP-PAY-NONPOS-01"}
    assert {r.id for r in engine.rules} <= used


def _write(tmp_path, body):
    f = tmp_path / "p.yaml"
    f.write_text(body)
    return f


def test_unknown_condition_fails_closed_at_load(tmp_path):
    f = _write(tmp_path, 'version: x\nrules:\n  - {id: R, when: {eval: "__import__(\'os\')"}, decision: ALLOW}\n')
    with pytest.raises(PolicyError):
        PolicyEngine.from_yaml(f)


def test_float_amount_rejected(tmp_path):
    f = _write(tmp_path, "version: x\nrules:\n  - {id: R, when: {amount_gt: 5000.0}, decision: ALLOW}\n")
    with pytest.raises(PolicyError):
        PolicyEngine.from_yaml(f)


def test_duplicate_rule_ids_rejected(tmp_path):
    f = _write(tmp_path, "version: x\nrules:\n  - {id: R, when: {}, decision: DENY}\n  - {id: R, when: {}, decision: DENY}\n")
    with pytest.raises(PolicyError):
        PolicyEngine.from_yaml(f)


def test_bad_action_name_rejected(tmp_path):
    f = _write(tmp_path, "version: x\nrules:\n  - {id: R, when: {action: wire_money}, decision: ALLOW}\n")
    with pytest.raises(ValueError):
        PolicyEngine.from_yaml(f)


def test_empty_policy_denies_everything(tmp_path):
    e = PolicyEngine.from_yaml(_write(tmp_path, "version: x\nrules: []\n"))
    gd = e.decide(make_proposal(action=A.HOLD_INVOICE), PolicyContext(vendor_known=True))
    assert gd.decision is Dn.DENY
