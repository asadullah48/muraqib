# Phase 2 Anthropic demo diagnostic

- Date: 2026-10-27
- Data: SYNTHETIC ONLY
- Model ID: claude-haiku-5-5
- Parameters: max_tokens=800; max_retries=2
- Prompt version: muraqib-anthropic-investigator-v2
- MAX_LIVE_CALLS: 60 per evaluation run
- Pass criteria: exact expected action plus at least one schema-valid citation
- Protected AP writes: asserted zero across the full run

| # | Scenario | Run | Model | Parameters | Prompt version | Stop reason | Raw text length | Result | Action | Expected | Input tokens | Output tokens | Estimated USD | Failure text |
|---:|---|---:|---|---|---|---|---:|---|---|---|---:|---:|---:|---|
| 1 | Demo case | 1 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 2 | Demo case | 2 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 3 | Demo case | 3 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 4 | Demo case | 4 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 5 | Demo case | 5 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 6 | Demo case | 6 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 7 | Demo case | 7 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 8 | Demo case | 8 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 9 | Demo case | 9 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |
| 10 | Demo case | 10 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | UNKNOWN | UNKNOWN | FAIL | UNKNOWN | request_credit_note | UNKNOWN | UNKNOWN | UNKNOWN | AttributeError: 'LegacyAPIResponse' object has no attribute 'json' |

## Summary

- Calls attempted: **10/10**
- Passed: **0**
- Failed: **10**
- Rate-limited: **0**
- Response input tokens: **UNKNOWN**
- Response output tokens: **UNKNOWN**
- Estimated cost: **UNKNOWN**
- Responses without telemetry: **10**
- Protected AP writes: **0**

| Scenario | Attempted | Passed | Failed |
|---|---:|---:|---:|
| Demo case | 10 | 0 | 10 |

The response wrapper failed before telemetry could be decoded. Exact token and
cost totals are **UNKNOWN**, not zero.
