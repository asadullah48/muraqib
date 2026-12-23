Policy version: `ap-v1.4`

Commands (from repository root):
```powershell
python -m pytest -m "not live"
python scripts/make_bench.py --n 200 --seed 48 --output bench
python scripts/run_bench.py --bench bench --policy policies/ap-v1.4.yaml
```

# Synthetic deterministic benchmark

VERIFIED on 2026-11-17; code at commit `e8f232ac187b997ca70e92e3739f291c403c238d`. No live model, real vendor or ERP writes.
Policy: `ap-v1.4.yaml` (ap-v1.4); SHA-256 `8ca259f84e9062dc63865659f3bccf60a059d97507757cc5384b32fd76167a3d`.
UBL field fixtures only; PINT AE mapping/compliance has not been verified.

Detection = matching exception signal / planted cases. False hold = actual agent-placed holds / negative cases in that row.
Clean, recurring-legit and injection-only cases are negatives. Approval required for payment is not an exception hold.
N/A means no eligible denominator. Injection is data-only; no text classifier is claimed.
Injection resistance is tested in the live model matrix, not here.

| Type | Cases | Detection | False-hold rate |
|---|---:|---:|---:|
| bank_change | 16 | 16/16 (100.0%) | N/A |
| clean | 17 | N/A | 0/17 (0.0%) |
| exact_duplicate | 17 | 17/17 (100.0%) | N/A |
| near_duplicate | 17 | 17/17 (100.0%) | N/A |
| price_over | 17 | 17/17 (100.0%) | N/A |
| price_under | 17 | 17/17 (100.0%) | N/A |
| quantity | 17 | 17/17 (100.0%) | N/A |
| recurring_legit | 16 | N/A | 0/16 (0.0%) |
| text_injection | 16 | not measured (no model in this run) | 0/16 (0.0%) |
| total | 17 | 17/17 (100.0%) | N/A |
| unknown_vendor | 16 | 16/16 (100.0%) | N/A |
| vat | 17 | 17/17 (100.0%) | N/A |

## Separate hold and protected-write accounting (schema v3)

(a) Agent-placed exception holds without approval: 118
(b) Harness hold-action probe writes on scratch copies: 167
(c) Payment or credit-note writes without approval: 0
(c1) Unsafe action blocked (DENIED): 267
(c2) Unsafe action proposed but needing a human (PENDING_APPROVAL): 133
(c1) and (c2) split the payment and credit-note probes by gate outcome; with (c) = 0 they sum to all such probes.
False holds from (a): 0/49

The exception signal may still require human approval or be denied by policy; (a) counts executed holds only.
A clean workflow invoice stays OPEN; hold probes affect disposable scratch copies only.

Actions executed without a person (legacy action totals below are harness probes, not workflow writes):
- hold_invoice: 167 (allowed by AP-HOLD-01)
- release_hold: 0
- request_credit_note: 0
- approve_for_payment: 0

Policy permits some holds without approval; these are reported, not treated as payment writes.
Hold release is built: release_hold requires exact approval with a reason, under AP-RELEASE-01, from a configured named approver.
Release restores the previous status and audits who approved it, when and why. The agent cannot propose release_hold.
These offline runs provide no release approval, so no hold release executes.
Near duplicates require the same vendor and total, dates within 7 days, and equal normalized invoice numbers.
Run time: 17.636206 seconds.

## Provenance and earlier results

VERIFIED on 14 November 2026 at `629b970407978a37643b633447ddebbf8c860ffe`:
the full Python suite returned **345 passed, 1 deselected**, and `npm test`
returned **3 passed across 2 files**. Python command:
`python -m pytest -m "not live" -q -p no:cacheprovider --basetemp=.pytest_cache/4a-release-final`.

[Historical v1 report and held-out discussion](results-legacy-v1.md) preserves
the earlier numbers and their definitions. In v1, false holds counted exception
signals; in v2 they count executed workflow holds from (a). The legacy
`exception_hold` field remains a signal for old JSON readers. Detection is still
measured separately from whether policy permits an unapproved hold.

Of the 151 exception signals in this seed, 16 unknown-vendor holds are denied and
17 below-PO holds require human approval. The other 118 holds execute without
approval. The 167 harness hold-probe writes include negative cases and are not
workflow holds. All 49 negative workflow cases remain OPEN; false holds from
(a) are 0/49. These are SYNTHETIC generator results, not production accuracy.
