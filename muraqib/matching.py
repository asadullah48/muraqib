"""Deterministic 3-way match: PO <-> delivery note <-> invoice.

Scope note: VAT check validates the *synthetic scenario's* expected 5% standard
rate only. It is not a UAE tax-compliance engine (zero-rated/exempt cases exist).
"""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher

from pydantic import BaseModel, ConfigDict

from .bill_text import bill_text_discrepancies
from .models import (
    DeliveryNote,
    Discrepancy,
    DiscrepancyKind as K,
    Invoice,
    InvoiceHistory,
    PurchaseOrder,
)

CENT = Decimal("0.01")
SCENARIO_VAT_RATE = Decimal("0.05")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


class MatchResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    discrepancies: tuple[Discrepancy, ...]
    unmapped_invoice_skus: tuple[str, ...]

    @property
    def kinds(self) -> frozenset[K]:
        return frozenset(d.kind for d in self.discrepancies)

    @property
    def clean(self) -> bool:
        return not self.discrepancies


def invoice_key(inv: Invoice) -> tuple[str, str]:
    """Duplicate detection key: same vendor + same supplier invoice number."""
    return (inv.vendor_id, inv.invoice_id.strip().upper())


def normalize_invoice_number(number: str) -> str:
    """Ignore case, whitespace, dashes/slashes and numeric-part leading zeros."""
    compact = re.sub(r"[\s/\-]+", "", number.casefold())
    return re.sub(r"[0-9]+", lambda m: m[0].lstrip("0") or "0", compact)


NEAR_DUPLICATE_NAME_THRESHOLD = 0.85  # difflib ratio; "al noor" vs "al nour" scores 0.857
NEAR_DUPLICATE_WINDOW_DAYS = 7
_NAME_NOISE = {"llc", "fze", "fzco", "trading"}


class InvoiceHeader(BaseModel):
    """The fields the near-duplicate check compares across invoices."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    invoice_id: str
    supplier_name: str
    invoice_date: date
    total: Decimal


def normalise_supplier_name(name: str) -> str:
    words = re.sub(r"[^\w\s]", "", name.lower()).split()
    return " ".join(w for w in words if w not in _NAME_NOISE)


def near_duplicate_supplier(
    current: InvoiceHeader,
    prior: Iterable[InvoiceHeader],
    *,
    threshold: float = NEAR_DUPLICATE_NAME_THRESHOLD,
    window_days: int = NEAR_DUPLICATE_WINDOW_DAYS,
) -> tuple[Discrepancy, ...]:
    """Same total, dates within the window, supplier names near-identical after normalising.
    Records the earlier invoice id as expected and the current one as actual.
    A prior record identical to the current one is the same invoice and is skipped."""
    name = normalise_supplier_name(current.supplier_name)
    return tuple(
        Discrepancy(kind=K.NEAR_DUPLICATE_SUPPLIER, field="invoice_id",
                    expected=p.invoice_id, actual=current.invoice_id)
        for p in prior
        if p != current
        and q(p.total) == q(current.total)
        and abs((p.invoice_date - current.invoice_date).days) <= window_days
        and SequenceMatcher(None, name, normalise_supplier_name(p.supplier_name)).ratio() >= threshold
    )


def match(
    po: PurchaseOrder,
    dn: DeliveryNote,
    inv: Invoice,
    *,
    price_tolerance_pct: Decimal = Decimal("0"),
    price_under_tolerance_pct: Decimal = Decimal("0"),
    seen_invoice_keys: frozenset[tuple[str, str]] = frozenset(),
    seen_invoices: tuple[InvoiceHistory, ...] = (),
    vat_rate: Decimal = SCENARIO_VAT_RATE,
) -> MatchResult:
    out: list[Discrepancy] = []

    def add(kind, field, expected, actual, sku=None):
        out.append(Discrepancy(kind=kind, field=field, expected=str(expected), actual=str(actual), sku=sku))

    exact = invoice_key(inv) in seen_invoice_keys or any(
        invoice_key(inv) == (prior.vendor_id, prior.invoice_id.strip().upper())
        for prior in seen_invoices
    )
    if exact:
        add(K.DUPLICATE_INVOICE, "invoice_id", "unseen", inv.invoice_id)
    elif inv.issue_date is not None:
        number = normalize_invoice_number(inv.invoice_id)
        if number and any(
            prior.vendor_id == inv.vendor_id
            and prior.total == inv.total
            and abs((inv.issue_date - prior.issue_date).days) <= 7
            and normalize_invoice_number(prior.invoice_id) == number
            for prior in seen_invoices
        ):
            add(K.NEAR_DUPLICATE_INVOICE, "invoice_id", "unseen normalized number within 7 days", inv.invoice_id)
    if inv.vendor_id != po.vendor_id:
        add(K.VENDOR_MISMATCH, "vendor_id", po.vendor_id, inv.vendor_id)
    if inv.currency != po.currency:
        add(K.CURRENCY_MISMATCH, "currency", po.currency, inv.currency)
    if not inv.po_id.strip():
        # Never guess or fill in a PO: ask the supplier for it.
        add(K.PO_MISMATCH, "po_id", "Ask the supplier to provide the PO number", "")
    elif inv.po_id != po.po_id:
        add(K.PO_MISMATCH, "po_id", po.po_id, inv.po_id)
    if dn.po_id != po.po_id:
        add(K.PO_MISMATCH, "delivery_note.po_id", po.po_id, dn.po_id)

    po_by_sku = {l.sku: l for l in po.lines}
    delivered: dict[str, Decimal] = defaultdict(Decimal)
    for l in dn.lines:
        delivered[l.sku] += l.qty
    invoiced: dict[str, Decimal] = defaultdict(Decimal)

    unmapped: list[str] = []
    computed_subtotal = Decimal("0")
    for line in inv.lines:
        computed_subtotal += line.qty * line.unit_price
        po_line = po_by_sku.get(line.sku)
        if po_line is None:
            unmapped.append(line.sku)
            add(K.UNMAPPED_LINE, "lines.sku", "a PO sku", line.sku, line.sku)
            continue
        invoiced[line.sku] += line.qty
        limit = po_line.unit_price * (Decimal("1") + price_tolerance_pct / Decimal("100"))
        if line.unit_price > limit:
            add(K.PRICE_OVER_TOLERANCE, "lines.unit_price", po_line.unit_price, line.unit_price, line.sku)
        # Separate tolerance: a lower price can mean lower grade, short delivery or a typo.
        floor = po_line.unit_price * (Decimal("1") - price_under_tolerance_pct / Decimal("100"))
        if line.unit_price < floor:
            add(K.PRICE_UNDER_PO, "lines.unit_price", po_line.unit_price, line.unit_price, line.sku)

    for sku, qty in invoiced.items():
        if qty > po_by_sku[sku].qty:
            add(K.QTY_EXCEEDS_ORDERED, "lines.qty", po_by_sku[sku].qty, qty, sku)
        if qty > delivered.get(sku, Decimal("0")):
            add(K.QTY_EXCEEDS_DELIVERED, "lines.qty", delivered.get(sku, Decimal("0")), qty, sku)

    computed_subtotal = q(computed_subtotal)
    if q(inv.subtotal) != computed_subtotal:
        add(K.SUBTOTAL_MISMATCH, "subtotal", computed_subtotal, inv.subtotal)
    expected_vat = q(computed_subtotal * vat_rate)
    if q(inv.vat_amount) != expected_vat:
        add(K.VAT_MISMATCH, "vat_amount", expected_vat, inv.vat_amount)
    if q(inv.total) != q(inv.subtotal + inv.vat_amount):
        add(K.TOTAL_MISMATCH, "total", q(inv.subtotal + inv.vat_amount), inv.total)

    out.extend(bill_text_discrepancies(inv.notes))
    return MatchResult(discrepancies=tuple(out), unmapped_invoice_skus=tuple(unmapped))
