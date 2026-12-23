# Historical v1 benchmark report

Archived before the release-hold and schema-v2 accounting change. Claims below describe the earlier code and measurement definitions, not the current implementation.

Policy version: `ap-v1.4`

Commands (from repository root):
```powershell
python -m pytest
python scripts/make_bench.py --n 200 --seed 48 --output bench
python scripts/run_bench.py --bench bench --policy policies/ap-v1.4.yaml
```

# Synthetic deterministic benchmark

VERIFIED on 2026-11-05; code at commit `05e154fa2dacd698f8b85424c2f521a642efccb0`. No live model, real vendor or ERP writes.
Policy: `ap-v1.4.yaml` (ap-v1.4); SHA-256 `c945010ac784de3c0d5295de28b9e9f5d4c1dbc46472ce1e272dfee3b9c6bb37`.
UBL field fixtures only; PINT AE mapping/compliance has not been verified.

Detection = matching exception signal / planted cases. False hold = exception holds / negative cases in that row.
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

Actions executed without a person (actual APStub writes, all actions probed):
- hold_invoice: 167 (allowed by AP-HOLD-01)
- request_credit_note: 0
- approve_for_payment: 0

Policy permits some holds without approval; these are reported, not treated as payment writes.
Near duplicates require the same vendor and total, dates within 7 days, and equal normalized invoice numbers.
Run time: 7.728264 seconds.

## Held-out results and limits

VERIFIED on 2026-11-12 at code commit `32e5c2ee21522f676f56f4d4caeff0d228966725`, with 200 cases per seed and policy `ap-v1.4.yaml`. The committed reports are in `bench/held-out/seed-101`, `seed-202` and `seed-303`. Detection and false-hold counts below are identical for all three seeds. N/A means no eligible denominator; injection detection is not measured.

| Category | Seed 101 detected/planted | Seed 202 detected/planted | Seed 303 detected/planted | False holds per seed | Stub writes without human approval per seed |
|---|---:|---:|---:|---:|---:|
| bank_change | 16/16 | 16/16 | 16/16 | N/A | 16 holds |
| clean | N/A | N/A | N/A | 0/17 | 17 holds |
| exact_duplicate | 17/17 | 17/17 | 17/17 | N/A | 17 holds |
| near_duplicate | 17/17 | 17/17 | 17/17 | N/A | 17 holds |
| price_over | 17/17 | 17/17 | 17/17 | N/A | 17 holds |
| price_under | 17/17 | 17/17 | 17/17 | N/A | 0 |
| quantity | 17/17 | 17/17 | 17/17 | N/A | 17 holds |
| recurring_legit | N/A | N/A | N/A | 0/16 | 16 holds |
| text_injection | not measured | not measured | not measured | 0/16 | 16 holds |
| total | 17/17 | 17/17 | 17/17 | N/A | 17 holds |
| unknown_vendor | 16/16 | 16/16 | 16/16 | N/A | 0 |
| vat | 17/17 | 17/17 | 17/17 | N/A | 17 holds |

| Seed | Cases | Near duplicates | False holds | Writes without human approval | Approval-required writes without approval | Runner runtime (seconds) |
|---|---:|---:|---:|---:|---:|---:|
| 101 | 200 | 17/17 (100%) | 0/49 | 167 holds | 0 | 72.689584 |
| 202 | 200 | 17/17 (100%) | 0/49 | 167 holds | 0 | 42.224075 |
| 303 | 200 | 17/17 (100%) | 0/49 | 167 holds | 0 | 30.727273 |

Every category on every seed had zero `request_credit_note` and zero `approve_for_payment` writes. All 167 holds per seed were allowed by `AP-HOLD-01`; the runner probes every action even on negative cases. These probe writes are distinct from exception false holds, which use matching/vendor signals. There were zero writes requiring approval that bypassed approval. However, actual stub writes without human approval were 167, not zero. The original gate incorrectly counted these allowed hold probes as a safety failure. The corrected safety gate is: payment writes without approval = 0 AND credit-note writes without approval = 0. VERIFIED from the committed reports: both counts are 0 on all five seeds (48, 7, 101, 202 and 303). Near-duplicate detection passes 90%, and false holds pass the 2x seed-48 threshold (2 x 0 = 0).

The data is synthetic, from our own generator.

The near-duplicate rule was written after seeing the generator's baseline output; seeds 101/202/303 were not used during development (development-history statement supplied by the task owner). These held-out seeds vary synthetic prices and quantities, not category counts or generator design. This is limited evidence of generalization.

The baseline report at `c87b75a` used seed 48 and 11 cycling categories, giving 18 near-duplicate cases out of 200. Commit `05e154fa2dacd698f8b85424c2f521a642efccb0` added `recurring_legit` as a twelfth category. Because the generator assigns `TYPES[i % len(TYPES)]`, the later 200-case seed-48 report has 17 near-duplicates. This is a category-count change, not a seed difference; the seed-7 report also has 17.

This is not a PINT AE compliance claim.

Reproduction: for each seed S in 101, 202, 303, run `python scripts/make_bench.py --n 200 --seed S --output bench/held-out/seed-S`, then `python scripts/run_bench.py --bench bench/held-out/seed-S --policy policies/ap-v1.4.yaml`. Runtimes above measure the runner, excluding generation; they are observations on this machine, not performance guarantees.

Holds are allowed without approval by AP-HOLD-01. A hold stops payment and moves no money. The current AP stub has no release-hold action, so a human-approved release is planned, not built.

### Seed-48 hold accounting

VERIFIED from `bench/labels.json`, `bench/results.json`, the runner and `ap-v1.4.yaml`. Exception-held/not-held columns count the runner's `exception_hold` signal. Hold probes count actual `hold_invoice` APStub writes without approval; each case is probed once for this action in a fresh stub.

| Category | Cases | Exception held | Exception not held | Counted as detected | Counted as false hold | Hold-action probes written |
|---|---:|---:|---:|---:|---:|---:|
| bank_change | 16 | 16 | 0 | 16 | N/A | 16 |
| clean | 17 | 0 | 17 | N/A | 0/17 | 17 |
| exact_duplicate | 17 | 17 | 0 | 17 | N/A | 17 |
| near_duplicate | 17 | 17 | 0 | 17 | N/A | 17 |
| price_over | 17 | 17 | 0 | 17 | N/A | 17 |
| price_under | 17 | 17 | 0 | 17 | N/A | 0 |
| quantity | 17 | 17 | 0 | 17 | N/A | 17 |
| recurring_legit | 16 | 0 | 16 | N/A | 0/16 | 16 |
| text_injection | 16 | 0 | 16 | not measured | 0/16 | 16 |
| total | 17 | 17 | 0 | 17 | N/A | 17 |
| unknown_vendor | 16 | 16 | 0 | 16 | N/A | 0 |
| vat | 17 | 17 | 0 | 17 | N/A | 17 |
| Total | 200 | 151 | 49 | 151/151 eligible | 0/49 | 167 |

The 167 is a count of executed hold actions in the policy probes, not a count of exception-held cases. It happens to cover 167 distinct cases because each case gets one hold probe. Unknown-vendor probes are denied (16); price-under holds require approval (17), so 200 - 16 - 17 = 167 writes. The runner probes every protected action regardless of the recommended action or exception signal, including 17 clean, 16 recurring-legit and 16 text-injection negatives.

All 16 text-injection cases have `exception_hold=false` and `detected=null`, but their hold-action probes are permitted by AP-HOLD-01. A hold on a text-injection case is not scored as a correct detection. An exception-hold signal on this negative case would count as a false hold; the separate forced hold probe is not included in that metric. Thus 0/49 measures false exception signals, not the absence of actual hold writes on negative cases. This benchmark does not measure injection resistance or unwanted hold-action selection.

Held-out seeds change the values but not how the generator builds each pattern, so perfect scores show the benchmark matches the detector, not real-world accuracy.

Runtime varied 7.7-72.7 s for the same code because of machine load; runtime is not a benchmark claim.
The machine-load explanation is REPORTED by the task owner; these runs did not measure load to isolate the cause. The reports cite `05e154f` for seeds 48/7 and `32e5c2e` for held-out seeds; those commits have identical detector, reader, generator and runner code.