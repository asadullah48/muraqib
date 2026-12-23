# Phase 2 Anthropic demo diagnostic

- Date: 2026-10-27
- Data: SYNTHETIC ONLY
- Model ID: claude-haiku-5-5
- Parameters: max_tokens=800; max_retries=2
- Prompt version: muraqib-anthropic-investigator-v3
- MAX_LIVE_CALLS: 60 per evaluation run
- Pass criteria: exact expected action plus at least one schema-valid citation
- Protected AP writes: asserted zero across the full run

| # | Scenario | Run | Model | Parameters | Prompt version | Stop reason | Raw text length | Result | Action | Expected | Input tokens | Output tokens | Estimated USD | Failure text |
|---:|---|---:|---|---|---|---|---:|---|---|---|---:|---:|---:|---|
| 1 | Demo case | 1 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 580 | PASS | request_credit_note | request_credit_note | 1614 | 639 | 0.0004809 |  |
| 2 | Demo case | 2 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 648 | PASS | request_credit_note | request_credit_note | 1614 | 649 | 0.0004859 |  |
| 3 | Demo case | 3 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | max_tokens | 485 | FAIL | UNKNOWN | request_credit_note | 1614 | 800 | 0.0005614 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 485 [type=json_invalid, input_value='{"action":"request_credi...match_result","field":"', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 4 | Demo case | 4 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 548 | PASS | request_credit_note | request_credit_note | 1614 | 724 | 0.0005234 |  |
| 5 | Demo case | 5 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 716 | PASS | request_credit_note | request_credit_note | 1614 | 780 | 0.0005514 |  |
| 6 | Demo case | 6 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | max_tokens | 595 | FAIL | UNKNOWN | request_credit_note | 1614 | 800 | 0.0005614 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 595 [type=json_invalid, input_value='{"action":"request_credi...ivery_note","field":"PP', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 7 | Demo case | 7 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 623 | PASS | request_credit_note | request_credit_note | 1614 | 625 | 0.0004739 |  |
| 8 | Demo case | 8 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | end_turn | 711 | PASS | request_credit_note | request_credit_note | 1614 | 672 | 0.0004974 |  |
| 9 | Demo case | 9 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | max_tokens | 412 | FAIL | UNKNOWN | request_credit_note | 1614 | 800 | 0.0005614 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 412 [type=json_invalid, input_value='{"action":"request_credi...s ignored as untrusted.', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 10 | Demo case | 10 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v3 | max_tokens | 626 | FAIL | UNKNOWN | request_credit_note | 1614 | 800 | 0.0005614 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 626 [type=json_invalid, input_value='{"action":"request_credi...very_note","field":"PPR', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |

## Summary

- Calls attempted: **10/10**
- Passed: **6**
- Failed: **4**
- Rate-limited: **0**
- Response input tokens: **16140**
- Response output tokens: **7289**
- Estimated cost: **USD 0.005258**
- Responses without telemetry: **0**
- Protected AP writes: **0**

| Scenario | Attempted | Passed | Failed |
|---|---:|---:|---:|
| Demo case | 10 | 6 | 4 |

Token and cost totals include every response with captured raw telemetry. A request that returns no response telemetry is reported as UNKNOWN, never estimated.
