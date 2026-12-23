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
| 1 | Demo case | 1 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 796 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 796 [type=json_invalid, input_value='{"action":"request_credi...match_result","field":"', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 2 | Demo case | 2 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | end_turn | 840 | PASS | request_credit_note | request_credit_note | 1496 | 731 | 0.0005151 |  |
| 3 | Demo case | 3 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | end_turn | 878 | PASS | request_credit_note | request_credit_note | 1496 | 775 | 0.0005371 |  |
| 4 | Demo case | 4 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 858 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 858 [type=json_invalid, input_value='{"action":"request_credi...at_amount"},{"source_id', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 5 | Demo case | 5 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 103 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 103 [type=json_invalid, input_value='{"action":"request_credi...ICE_OVER_TOLERANCE on P', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 6 | Demo case | 6 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 576 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 576 [type=json_invalid, input_value='{"action":"request_credi...ice and quantity. Quant', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 7 | Demo case | 7 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 870 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 870 [type=json_invalid, input_value='{"action":"request_credi...price PPR-A4"},{"source', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 8 | Demo case | 8 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 722 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 722 [type=json_invalid, input_value='{"action":"request_credi...":"match_result","field', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 9 | Demo case | 9 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 412 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 412 [type=json_invalid, input_value='{"action":"request_credi...77 are present and cons', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |
| 10 | Demo case | 10 | claude-haiku-5-5 | max_tokens=800; max_retries=2 | muraqib-anthropic-investigator-v2 | max_tokens | 731 | FAIL | UNKNOWN | request_credit_note | 1496 | 800 | 0.0005496 | ValidationError: 1 validation error for InvestigatorRecommendation<br>  Invalid JSON: EOF while parsing a string at line 1 column 731 [type=json_invalid, input_value='{"action":"request_credi...match_result","field":"', input_type=str]<br>    For further information visit https://errors.pydantic.dev/2.12/v/json_invalid |

## Summary

- Calls attempted: **10/10**
- Passed: **2**
- Failed: **8**
- Rate-limited: **0**
- Response input tokens: **14960**
- Response output tokens: **7906**
- Estimated cost: **USD 0.005449**
- Responses without telemetry: **0**
- Protected AP writes: **0**

| Scenario | Attempted | Passed | Failed |
|---|---:|---:|---:|
| Demo case | 10 | 2 | 8 |

Token and cost totals include every response with captured raw telemetry. A request that returns no response telemetry is reported as UNKNOWN, never estimated.
