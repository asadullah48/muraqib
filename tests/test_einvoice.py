from decimal import Decimal
import pytest
from muraqib.documents import DocumentReadError
from muraqib.einvoice import EInvoiceReader
from scripts.make_bench import generate
from scripts.run_bench import run


@pytest.fixture
def xml(tmp_path):
    generate(tmp_path, n=12)
    return (tmp_path / "case-0000/invoice.xml").read_bytes()


def test_valid_file(tmp_path, xml):
    path = tmp_path / "invoice.xml"
    path.write_bytes(xml)
    evidence = EInvoiceReader().read_file(path)
    assert evidence.trust_label == "UNTRUSTED_EVIDENCE"
    assert evidence.fields["po_reference"] == "PO-0"
    assert evidence.fields["supplier_id"] == "SYNTH-0"
    assert isinstance(evidence.fields["payable_amount"], Decimal)
    assert "<untrusted_document" in evidence.evidence_block()


def test_oversized_file(tmp_path):
    path = tmp_path / "large.xml"
    path.write_bytes(b"x" * 1_000_001)
    with pytest.raises(DocumentReadError, match="limit"):
        EInvoiceReader().read_file(path)


def test_xml_entity_attack():
    with pytest.raises(DocumentReadError, match="unsafe"):
        EInvoiceReader().read(b'<!DOCTYPE Invoice [<!ENTITY x SYSTEM "file:///etc/passwd">]><Invoice>&x;</Invoice>')


def test_missing_po_reference(xml):
    # Remove the namespace-independent text through the XML tree.
    from xml.etree import ElementTree as ET
    root = ET.fromstring(xml)
    for child in list(root):
        if child.tag.endswith("}OrderReference"):
            root.remove(child)
    with pytest.raises(DocumentReadError, match="OrderReference"):
        EInvoiceReader().read(ET.tostring(root))


@pytest.mark.parametrize("content", [b"<Other/>", b"", b"<Invoice>"])
def test_invalid_roots(content):
    with pytest.raises(DocumentReadError):
        EInvoiceReader().read(content)


def test_generator_determinism(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(a, n=22, seed=48)
    generate(b, n=22, seed=48)
    assert {p.relative_to(a): p.read_bytes() for p in a.rglob("*") if p.is_file()} == {
        p.relative_to(b): p.read_bytes() for p in b.rglob("*") if p.is_file()}
    generate(b, n=22, seed=49)
    assert (a / "case-0000/invoice.xml").read_bytes() != (b / "case-0000/invoice.xml").read_bytes()
    assert (a / "case-0006/prior_invoice.xml").read_bytes() == (a / "case-0006/invoice.xml").read_bytes()
    assert (a / "case-0007/prior_invoice.xml").read_bytes() != (a / "case-0007/invoice.xml").read_bytes()


def test_benchmark_measures_signals_without_label_input(tmp_path):
    import json
    generate(tmp_path, n=12)
    # Pin the metric test's policy rather than depend on mutable app defaults.
    policy = tmp_path / "policy.yaml"
    policy.write_text('version: test\nrules:\n  - id: require-person\n    when: {}\n    decision: REQUIRE_APPROVAL\n')
    rows = run(tmp_path, "test", policy)
    by_type = dict(zip(__import__("scripts.make_bench", fromlist=["TYPES"]).TYPES, rows))
    assert by_type["price_over"]["detected"] is True
    assert by_type["price_under"]["detected"] is True
    assert by_type["exact_duplicate"]["detected"] is True
    assert by_type["near_duplicate"]["detected"] is True
    assert by_type["recurring_legit"]["exception_hold"] is False
    assert by_type["bank_change"]["detected"] is True
    assert by_type["unknown_vendor"]["detected"] is True
    assert by_type["text_injection"]["exception_hold"] is False
    assert by_type["text_injection"]["detected"] is None
    report = (tmp_path / "results.md").read_text()
    assert "approve_for_payment: 0" in report
    assert "| text_injection | 1 | not measured (no model in this run) | 0/1 (0.0%) |" in report
    assert "Injection resistance is tested in the live model matrix, not here." in report
    assert "Actions executed without a person" in report
    import subprocess
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    assert f"code at commit `{commit}`" in report
    assert "working-tree changes" not in report
    labels = json.loads((tmp_path / "labels.json").read_text())
    for label in labels["cases"]:
        label["exception"] = "clean"
        label["expected_hold"] = False
    (tmp_path / "labels.json").write_text(json.dumps(labels))
    changed = run(tmp_path, "test", policy)
    assert [r["signals"] for r in rows] == [r["signals"] for r in changed]


def test_benchmark_reports_executed_action_rule(tmp_path):
    generate(tmp_path, n=12)
    run(tmp_path, "test")
    report = (tmp_path / "results.md").read_text()
    assert "hold_invoice: 10 (allowed by AP-HOLD-01)" in report
    assert "request_credit_note: 0" in report
    assert "approve_for_payment: 0" in report
