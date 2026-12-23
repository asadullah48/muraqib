# SYNTHETIC DATA — not real entities
from datetime import date

import pytest
from pydantic import ValidationError

from muraqib.models import DiscrepancyKind as K, Vendor, VendorStatus
from muraqib.vendors import DEFAULT_VENDOR_FILE, VendorMaster, VendorMasterError

AS_OF = date(2026, 10, 26)


def make_vendor(**kw):
    base = dict(vendor_id="V-T-1", name="Test Vendor", status="active",
                bank_account_ref="************1001", last_bank_change_date=None)
    base.update(kw)
    return Vendor(**base)


def test_vendor_model_accepts_masked_bank_reference():
    v = make_vendor(last_bank_change_date=date(2026, 1, 5))
    assert v.status is VendorStatus.ACTIVE
    assert v.bank_account_ref.endswith("1001")


@pytest.mark.parametrize("ref", ["AE070331234567891001", "1001", "****", "**1001", "****10a1"])
def test_vendor_model_rejects_unmasked_or_malformed_bank_reference(ref):
    with pytest.raises(ValidationError):
        make_vendor(bank_account_ref=ref)


def test_vendor_model_rejects_unknown_status_and_extra_fields():
    with pytest.raises(ValidationError):
        make_vendor(status="paused")
    with pytest.raises(ValidationError):
        make_vendor(iban="AE07...")


def test_synthetic_vendor_file_loads():
    master = VendorMaster.from_yaml(DEFAULT_VENDOR_FILE)
    assert len(master.vendors) == 7
    assert master.get("V-SYNTH-001").name == "Vendor-A LLC"


def test_duplicate_vendor_ids_rejected():
    with pytest.raises(VendorMasterError):
        VendorMaster([make_vendor(), make_vendor()])


def test_vendor_file_with_unknown_field_fails_at_load(tmp_path):
    f = tmp_path / "v.yaml"
    f.write_text("vendors:\n  - {vendor_id: V1, name: X, status: active, "
                 "bank_account_ref: '****0001', iban: AE07}\n")
    with pytest.raises((VendorMasterError, ValidationError)):
        VendorMaster.from_yaml(f)


def test_known_means_listed_and_active():
    master = VendorMaster([
        make_vendor(vendor_id="V-ACTIVE"),
        make_vendor(vendor_id="V-BLOCKED", status="blocked"),
    ])
    assert master.is_known("V-ACTIVE") is True
    assert master.is_known("V-BLOCKED") is False   # blocked fails closed
    assert master.is_known("V-NOT-LISTED") is False


@pytest.mark.parametrize("changed,window,expected", [
    (date(2026, 10, 16), 30, True),    # 10 days ago
    (date(2026, 9, 26), 30, True),     # exactly 30 days: inside the window
    (date(2026, 9, 25), 30, False),    # 31 days
    (date(2026, 10, 16), 5, False),    # window is configurable
    (date(2026, 10, 30), 30, True),    # future-dated change fails closed
    (None, 30, False),                 # never changed
])
def test_bank_changed_recently(changed, window, expected):
    master = VendorMaster([make_vendor(last_bank_change_date=changed)])
    assert master.bank_changed_recently("V-T-1", as_of=AS_OF, window_days=window) is expected


def test_bank_change_default_window_is_30_days():
    master = VendorMaster([make_vendor(last_bank_change_date=date(2026, 9, 26))])
    assert master.bank_changed_recently("V-T-1", as_of=AS_OF) is True
    master = VendorMaster([make_vendor(last_bank_change_date=date(2026, 9, 25))])
    assert master.bank_changed_recently("V-T-1", as_of=AS_OF) is False


def test_bank_change_for_unlisted_vendor_is_false():
    # Unknown vendors are already denied by AP-VENDOR-01.
    assert VendorMaster([]).bank_changed_recently("V-NONE", as_of=AS_OF) is False


def test_negative_window_rejected():
    with pytest.raises(VendorMasterError):
        VendorMaster([make_vendor()]).bank_changed_recently("V-T-1", as_of=AS_OF, window_days=-1)


def test_policy_context_is_built_from_the_vendor_master():
    master = VendorMaster([make_vendor(last_bank_change_date=date(2026, 10, 20))])
    ctx = master.policy_context("V-T-1", frozenset({K.VAT_MISMATCH}), as_of=AS_OF)
    assert ctx.vendor_known is True
    assert ctx.bank_changed_recently is True
    assert ctx.discrepancy_kinds == {K.VAT_MISMATCH}
    unknown = master.policy_context("V-NOT-LISTED", frozenset(), as_of=AS_OF)
    assert (unknown.vendor_known, unknown.bank_changed_recently) == (False, False)
