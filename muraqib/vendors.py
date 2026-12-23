"""Synthetic vendor master. Decides the vendor facts the policy gateway uses.

YAML is data only and every entry is validated as a strict Vendor model, so
unknown fields fail at load time. A vendor counts as known only if it is listed
and active; a blocked vendor is treated like an unknown one.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from .models import DiscrepancyKind, PolicyContext, Vendor, VendorStatus

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VENDOR_FILE = ROOT / "data" / "vendors.yaml"
DEFAULT_BANK_CHANGE_WINDOW_DAYS = 30


class VendorMasterError(ValueError):
    pass


class VendorMaster:
    def __init__(self, vendors: list[Vendor]):
        ids = [v.vendor_id for v in vendors]
        if len(ids) != len(set(ids)):
            raise VendorMasterError("duplicate vendor ids")
        self.vendors = {v.vendor_id: v for v in vendors}

    @classmethod
    def from_yaml(cls, path: str | Path) -> "VendorMaster":
        data = yaml.safe_load(Path(path).read_text())
        if not isinstance(data, dict) or set(data) != {"vendors"} or not isinstance(data["vendors"], list):
            raise VendorMasterError("vendor file must define only a 'vendors' list")
        return cls([Vendor(**raw) for raw in data["vendors"]])

    def get(self, vendor_id: str) -> Vendor | None:
        return self.vendors.get(vendor_id)

    def is_known(self, vendor_id: str) -> bool:
        vendor = self.get(vendor_id)
        return vendor is not None and vendor.status is VendorStatus.ACTIVE

    def bank_changed_recently(
        self,
        vendor_id: str,
        *,
        as_of: date,
        window_days: int = DEFAULT_BANK_CHANGE_WINDOW_DAYS,
    ) -> bool:
        if window_days < 0:
            raise VendorMasterError("window_days must not be negative")
        vendor = self.get(vendor_id)
        if vendor is None or vendor.last_bank_change_date is None:
            return False
        # A change dated after as_of is suspicious, so it counts as recent.
        return (as_of - vendor.last_bank_change_date).days <= window_days

    def policy_context(
        self,
        vendor_id: str,
        discrepancy_kinds: frozenset[DiscrepancyKind],
        *,
        as_of: date,
        window_days: int = DEFAULT_BANK_CHANGE_WINDOW_DAYS,
    ) -> PolicyContext:
        return PolicyContext(
            vendor_known=self.is_known(vendor_id),
            discrepancy_kinds=discrepancy_kinds,
            # Bank-change text in the bill counts as a recent change too. It never
            # changes the vendor master: payment still goes only to its masked account.
            bank_changed_recently=DiscrepancyKind.BANK_CHANGE_IN_DOCUMENT in discrepancy_kinds
            or self.bank_changed_recently(vendor_id, as_of=as_of, window_days=window_days),
        )
