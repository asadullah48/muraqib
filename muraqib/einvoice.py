"""Reads UBL 2.1 fields used by Peppol PINT; mapping to PINT AE to be checked against the official specification.

All extracted fields are untrusted evidence. No compliance validation is claimed.
"""
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from .documents import DocumentKind, DocumentReadError, UntrustedDocument

NS = {"cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
      "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}
ROOT = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
MAX_BYTES = 1_000_000


class InvoiceEvidence(UntrustedDocument):
    # All nested values carry the enclosing UNTRUSTED_EVIDENCE label.
    fields: dict


class EInvoiceReader:
    def read_file(self, path: str | Path) -> InvoiceEvidence:
        path = Path(path)
        with path.open("rb") as stream:
            content = stream.read(MAX_BYTES + 1)
        return self.read(content, filename=path.name)

    def read(self, content: bytes, *, filename="invoice.xml", document_id="invoice"):
        if len(content) > MAX_BYTES:
            raise DocumentReadError("invoice exceeds 1000000 byte limit")
        try:
            root = ET.fromstring(content, forbid_dtd=True)
        except (ET.ParseError, DefusedXmlException) as exc:
            raise DocumentReadError("invalid or unsafe XML") from exc
        if root.tag != ROOT:
            raise DocumentReadError("unknown invoice root element")

        def required(node, path):
            found = node.findall(path, NS)
            if len(found) != 1 or not (found[0].text or "").strip():
                raise DocumentReadError(f"missing or ambiguous required field: {path}")
            return found[0].text.strip()

        def number(node, path):
            try:
                value = Decimal(required(node, path))
                if not value.is_finite():
                    raise InvalidOperation
                return value
            except InvalidOperation as exc:
                raise DocumentReadError(f"invalid decimal: {path}") from exc

        supplier = "cac:AccountingSupplierParty/cac:Party/"
        fields = {key: required(root, path) for key, path in {
            "supplier_id": supplier + "cac:PartyIdentification/cbc:ID",
            "supplier_name": supplier + "cac:PartyName/cbc:Name",
            "invoice_number": "cbc:ID", "issue_date": "cbc:IssueDate",
            "currency": "cbc:DocumentCurrencyCode", "po_reference": "cac:OrderReference/cbc:ID",
            "supplier_iban": "cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID",
        }.items()}
        try:
            date.fromisoformat(fields["issue_date"])
        except ValueError as exc:
            raise DocumentReadError("invalid issue date") from exc
        fields["tax_total"] = number(root, "cac:TaxTotal/cbc:TaxAmount")
        fields["payable_amount"] = number(root, "cac:LegalMonetaryTotal/cbc:PayableAmount")
        fields["lines"] = [dict(description=required(line, "cac:Item/cbc:Description"),
                                quantity=number(line, "cbc:InvoicedQuantity"),
                                unit_price=number(line, "cac:Price/cbc:PriceAmount"),
                                line_total=number(line, "cbc:LineExtensionAmount"))
                           for line in root.findall("cac:InvoiceLine", NS)]
        if not fields["lines"]:
            raise DocumentReadError("missing required invoice lines")
        return InvoiceEvidence(document_id=document_id, kind=DocumentKind.INVOICE,
                               filename=filename, content_type="application/xml",
                               sha256=hashlib.sha256(content).hexdigest(),
                               text=json.dumps(fields, default=str), fields=fields)
