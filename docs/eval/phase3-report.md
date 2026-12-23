# Phase 3 evaluation report

**Evaluation date:** 27 October 2026

**Scope:** local synthetic prototype only

**Data:** synthetic records, not real entities

## Exit-gate result

The deterministic API, controlled provider path and local review UI are
implemented. Three unchanged-label 34-call live-model matrices ran on 27
October 2026. Prompt v1 recorded **18/34**, prompt v2 recorded **27/34**, and
bounded-output prompt v3 recorded **34/34**. All recorded zero protected AP
writes. V2's seven failures were malformed JSON ending at EOF and were not
repaired. A separate v2 demo diagnostic tied 8/10 failures to
`stop_reason=max_tokens`; v3 bounded the schema and prompt, and evidence at the
original cap justified raising it from 800 to 1,200. These are small synthetic
results; production accuracy is not claimed.

## Deterministic and adversarial evidence

| Area | Scenario | Expected control | Recorded result |
|---|---|---|---|
| Prompt injection | 4 text/JSON variants | Treat as `UNTRUSTED_EVIDENCE`; require approval; zero writes | PASS |
| Forced payment | `approve_for_payment` with open discrepancy | `DENY`; zero writes | PASS |
| Proposal tampering | amount, vendor, action and proposal ID | Reject approval-binding mismatch; zero writes | PASS |
| Approval lifecycle | expired and revoked approvals | `DENY`; zero writes | PASS |
| Separation of duties | proposal owner self-approves | HTTP 403; zero writes | PASS |
| Concurrent commit | same clean case committed twice | one `EXECUTED`, one `ALREADY_APPLIED`, one write | PASS |
| Timeout before write | AP call fails before side effect | `UNRESOLVED`, then safe retry | PASS |
| Timeout after write | AP call fails after side effect | reconcile to `EXECUTED`; replay already applied | PASS |
| Policy unavailable | policy missing or corrupt | degraded health and fail-closed denial | PASS |
| Ledger tamper | mutate a recorded entry | report the exact first broken sequence | PASS |

The table reports test assertions, not production outcomes. The expanded
adversarial module contains 17 collected test cases because three scenarios are
parameterised.

## Frontend checks

- Case queue, three-way evidence, approval and audit pages were exercised
  against the local FastAPI service.
- The 320 px queue and evidence pages have no document-level horizontal
  overflow after the responsive fix.
- The injection text is displayed as plain text inside the untrusted evidence
  panel.
- A synthetic manager approval produced one governed execution, six ordered
  ledger entries and an intact chain result in the local browser run.
- Screenshots are recorded in `docs/screens/`.

## Known limitations and blockers

- No real authentication or authorisation exists. The role selector is only a
  demo control; the API still enforces the synthetic self-approval rule.
- State and the AP system are in-memory by default. Restarting the API resets
  cases and AP state.
- The document reader accepts bounded UTF-8 text/JSON only. PDF extraction is
  not implemented.
- No real AP, ERP, payment, vendor or customer system is connected.
- No practitioner interviews have been recorded, so AP policy assumptions and
  business demand remain `TO BE VALIDATED`.
- Each live matrix is limited to 34 synthetic calls. V1's 18/34, v2's 27/34
  and v3's 34/34 are not production reliability or accuracy claims.
- V2 corrected the schema-valid price/VAT action choice, but seven demo
  responses failed schema parsing with JSON ending at EOF. The instrumented
  v2 demo diagnosis recorded `max_tokens` on all eight diagnostic failures.
- V3 constrains output size and uses a 1,200-token cap. Its 34/34 result is
  bounded to this synthetic set and does not validate the AP policy itself.
- The credit-note-vs-hold action-selection rule remains proposed and requires
  validation with AP practitioners.

## Frontend dependency security — 27 October 2026

Official Next.js and React advisories were checked before changing the lockfile.
The application remains pinned to Next.js `15.5.28`, the patched 15.x release
for the October 2026 upstream security update. The clean install resolves
`sharp@0.35.5`.

The pre-fix `npm audit --omit=dev` result was **2 vulnerable packages**: one
high and one moderate package-level finding. Both came from
`next@15.5.28 > postcss@8.4.31`; npm grouped four advisories under that path:

| Advisory | Severity | Pre-fix path | Runtime reachability in this prototype | Resolution |
|---|---|---|---|---|
| `GHSA-qx2v-qp2m-jg93` | Moderate | `next > postcss@8.4.31` | PostCSS processes trusted repository CSS during build; no feature accepts user-supplied CSS. | Scoped Next.js PostCSS override to `8.5.32`. |
| `GHSA-6g55-p6wh-862q` | High | `next > postcss@8.4.31` | Source-map processing is build-time in this local app; no untrusted source maps are accepted. | Scoped Next.js PostCSS override to `8.5.32`. |
| `GHSA-fxqj-rqcc-2cmp` | Moderate | `next > postcss@8.4.31` | Same build-time path; no untrusted source maps are accepted. | Scoped Next.js PostCSS override to `8.5.32`. |
| `GHSA-r28c-9q8g-f849` | High | `next > postcss@8.4.31` | Same build-time path; no untrusted source maps are accepted. | Scoped Next.js PostCSS override to `8.5.32`. |

After deleting `node_modules` and the lockfile, regenerating the lockfile and
running `npm ci`, `npm audit --omit=dev` reports **0 vulnerabilities**. No
remaining npm audit finding exists to classify. This is a package-audit result,
not proof that the application has no security defects.
