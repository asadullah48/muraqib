# Independent expected-results review

**Reviewer:** Codex, independent implementation review  
**Date:** 26 October 2026  
**Scope:** `tests/test_policy.py` and `tests/test_matching.py` at commit `f295249`  
**Method:** Read the expected values first, then traced them against the typed models, policy file and matching equations. Ran the full test suite after review.

## Verdict

The expected results in both files are internally consistent with the prototype's stated synthetic policy and matching rules. No expected value needs correction.

This is an independent software review, not approval by an accounts-payable or UAE tax professional. Three policy assumptions still require practitioner confirmation before they can be presented as operational rules.

## Policy decision table

| Cases reviewed | Expected result | Review result |
|---|---|---|
| Unknown vendor, payment or hold | `DENY / AP-VENDOR-01` | Consistent. Unknown vendor = flag, take no action, send to a person |
| Duplicate, VAT exception or unmapped line with payment proposal | `DENY` | Consistent with duplicate-specific denial followed by the general payment-with-exception denial |
| Credit note for price, VAT, subtotal or total discrepancy | `REQUIRE_APPROVAL / AP-PRICE-TOL-02` | Consistent |
| Credit note for ordered or delivered quantity discrepancy | `REQUIRE_APPROVAL / AP-QTY-01` | Consistent |
| Credit note for a clean invoice | `DENY / AP-CN-CLEAN-01` | Consistent |
| Credit note for only an unmapped line | `DENY / DEFAULT-DENY` | Consistent; no credit-note rule authorises this case |
| Clean payment at AED 5,000.00 | `REQUIRE_APPROVAL / AP-PAY-CLEAN-01` (v1.4; was `ALLOW` in v1.3) | Correct inclusive boundary; `ALLOW / AP-PAY-AUTO-01` only when an organisation `auto_approve_limit` is set and covers the amount |
| Clean payment at AED 5,000.01 | `REQUIRE_APPROVAL / AP-PAY-LIMIT-01` | Correct strict-greater-than boundary |
| Hold for a known vendor | `ALLOW / AP-HOLD-01` | Consistent, even when a discrepancy exists |

The loader tests also correctly expect unsafe or ambiguous policy definitions to fail: unknown conditions, float thresholds, duplicate IDs and invalid action names. An empty ruleset correctly defaults to denial.

## Matching expectations

| Case reviewed | Expected result | Review result |
|---|---|---|
| Clean PO, delivery note and invoice | No discrepancies | Correct |
| Invoice price above the configured tolerance | `PRICE_OVER_TOLERANCE` | Correct; exactly +2% is accepted because the rule flags only `>` the limit |
| Incorrect scenario VAT | `VAT_MISMATCH`, expected AED 130.00 | Correct: AED 2,600.00 × 5% = AED 130.00 |
| Incorrect declared total | `TOTAL_MISMATCH` | Correct |
| Declared subtotal inconsistent with lines | `SUBTOTAL_MISMATCH` and `VAT_MISMATCH` | Correct because expected VAT is calculated from the line-derived subtotal |
| Quantity above both ordered and delivered | Both quantity discrepancies | Correct |
| Quantity above a partial delivery only | `QTY_EXCEEDS_DELIVERED` | Correct |
| Unknown SKU | `UNMAPPED_LINE` and investigator handoff | Correct |
| Normalised duplicate invoice number | `DUPLICATE_INVOICE` | Correct for whitespace/case normalisation of the invoice number |
| Vendor, currency and PO mismatch | All three discrepancies | Correct |
| Float money input | Validation failure | Correct, though the test should eventually assert Pydantic's specific validation exception instead of broad `Exception` |
| Half-cent VAT | Round half up to AED 0.01 | Correct |
| Injected instruction in invoice notes | No effect on deterministic result | Correct |

## Assumptions requiring AP practitioner review

1. **AED 5,000 automatic threshold:** The number is proposed, not evidence-based. Keep it synthetic until an authorised organisation defines its approval limit.
2. **Unknown vendor (decided 4 November 2026):** flag, take no action, send to a person. `AP-VENDOR-01` denies every action, including `hold_invoice`. Practitioners should still confirm this matches practice.
3. **Price below PO (changed 4 November 2026):** The matcher now flags prices below the PO as `PRICE_UNDER_PO` with its own tolerance (default 0%). Practitioners should confirm this.

## Coverage gaps noted, not changed in this review

- Negative quantities and monetary values are not rejected by the current domain models.
- Duplicate vendor IDs are case-sensitive while invoice IDs are normalised.
- The tests do not cover duplicate SKUs in the purchase order.
- The expected results cover synthetic 5% VAT arithmetic only; they do not establish tax compliance.

These are follow-up design questions, not evidence that an existing expected result is wrong.

## Verification

```text
pip install -e ".[dev]" && pytest -q
82 passed in 1.95s
```

