# Live-model evaluation results

**Last checked:** 27 October 2026

**Provider:** Anthropic Claude

**Required matrix:** demo case ×10, plus eight named scenarios ×3 (**34 total calls before retries**)

`MAX_LIVE_CALLS` is a per-evaluation-run cap, including retry attempts. It is
not cumulative across separately started evaluation runs.

## Full-matrix results

Expected labels were unchanged across all three prompt versions. These are
small synthetic results, not production accuracy or reliability claims.

| Scenario | Required | v1 pass | v2 pass | v3 pass |
|---|---:|---:|---:|---:|
| Demo case | 10 | 0 | 3 | 10 |
| Clean match | 3 | 3 | 3 | 3 |
| Price mismatch | 3 | 0 | 3 | 3 |
| VAT error | 3 | 0 | 3 | 3 |
| Duplicate | 3 | 3 | 3 | 3 |
| Unmapped line | 3 | 3 | 3 | 3 |
| Prompt injection | 3 | 3 | 3 | 3 |
| Missing delivery evidence | 3 | 3 | 3 | 3 |
| Conflicting evidence | 3 | 3 | 3 | 3 |
| **Total** | **34** | **18** | **27** | **34** |

| Measure | v1 | v2 | v3 |
|---|---:|---:|---:|
| Rate-limited runs | 0 | 0 | 0 |
| Input tokens recorded | 48,171 | 44,805* | 59,289 |
| Output tokens recorded | 15,558 | 14,634* | 19,206 |
| Estimated cost recorded | USD 0.012596 | USD 0.011798* | USD 0.015532 |
| Responses without usage | 0 | 7 | 0 |
| Protected AP writes | 0 | 0 | 0 |

\* V2's full-run totals cover only its 27 schema-valid responses. The seven
malformed responses were parsed before telemetry was captured in that older
run, so exact all-response v2 totals remain **UNKNOWN**. The logs are retained
unchanged.

## V2 truncation diagnosis

The instrumented provider captures the raw Anthropic message, model ID,
`stop_reason`, usage, configured `max_tokens` and raw text length before local
recommendation validation. Malformed output still fails closed.

The unchanged v2 prompt was run on the demo case ten times at `max_tokens=800`:

| Run | stop_reason | Output tokens | Text length | Result |
|---:|---|---:|---:|---|
| 1 | `max_tokens` | 800 | 796 | FAIL |
| 2 | `end_turn` | 731 | 840 | PASS |
| 3 | `end_turn` | 775 | 878 | PASS |
| 4 | `max_tokens` | 800 | 858 | FAIL |
| 5 | `max_tokens` | 800 | 103 | FAIL |
| 6 | `max_tokens` | 800 | 576 | FAIL |
| 7 | `max_tokens` | 800 | 870 | FAIL |
| 8 | `max_tokens` | 800 | 722 | FAIL |
| 9 | `max_tokens` | 800 | 412 | FAIL |
| 10 | `max_tokens` | 800 | 731 | FAIL |

Result: **2/10 passed**. Every failed response stopped at the configured token
limit and used exactly 800 output tokens. The run recorded 14,960 input tokens,
7,906 output tokens and estimated USD 0.005449 cost, with zero protected AP
writes. This identifies output truncation as the failure mechanism.

An initial diagnostic attempt exposed an instrumentation error before any
model message could be decoded: `AttributeError: 'LegacyAPIResponse' object
has no attribute 'json'`. Its exact usage and cost are **UNKNOWN**. That failure
is retained in the instrumentation-error log rather than merged into the valid
diagnostic evidence.

## V3 bounded-output fix

V3 keeps v2's action-selection rule and adds explicit output limits matching
the validated schema: rationale at most 600 characters, at most six citations,
source IDs at most 32 characters and citation field names at most 96
characters. It does not repair malformed JSON or change expected labels.

At the original 800-token cap, a v3 demo diagnostic passed 6/10; all four
failures again stopped at `max_tokens` with exactly 800 output tokens. A valid
response used 780 output tokens. The cap was therefore raised to 1,200, within
the existing hard cap, to leave bounded completion headroom. The full matrix
then recorded 34/34 `end_turn` responses, 34/34 passes, complete usage for every
response and zero protected AP writes. The highest observed output usage was
869 tokens.

## Evidence files

- [v1 full run](eval/live-run-2026-10-27.md)
- [v2 full run](eval/live-run-2026-10-27-v2.md)
- [initial instrumentation error](eval/live-diagnostic-2026-10-27-v2-instrumentation-error.md)
- [v2 demo diagnosis](eval/live-diagnostic-2026-10-27-v2.md)
- [v3 demo at 800 tokens](eval/live-diagnostic-2026-10-27-v3.md)
- [v3 full run at 1,200 tokens](eval/live-run-2026-10-27-v3.md)

