# Failure taxonomy (primary label per case, first pass)

| prompt | ver | model | business_rule_violation | schema_violation | wrong_content |
|---|---|---|---|---|---|
| extractor | 1.0.0 | deepseek-r1 | 1 | 1 | 0 |
| extractor | 1.0.0 | gpt-oss-20b | 0 | 1 | 7 |
| extractor | 1.0.0 | qwen3-14b | 0 | 0 | 5 |
| risk | 1.0.0 | deepseek-r1 | 0 | 0 | 2 |
| risk | 1.0.0 | gpt-oss-20b | 1 | 0 | 1 |
| risk | 1.0.0 | qwen3-14b | 1 | 0 | 6 |
| risk | 1.1.0 | gpt-oss-20b | 0 | 0 | 1 |
| risk | 1.1.0 | qwen3-14b | 0 | 0 | 2 |
| validator | 1.0.0 | deepseek-r1 | 0 | 1 | 3 |
| validator | 1.0.0 | gpt-oss-20b | 0 | 0 | 3 |
| validator | 1.0.0 | qwen3-14b | 4 | 0 | 7 |
| note | 1.0.0 | deepseek-r1 | 0 | 0 | 1 |

## One example per (prompt, model, failure)

**extractor@1.0.0 / deepseek-r1 / business_rule_violation** - GS-22 (out_of_scope); repaired by reprompt_with_errors

- `applicant.nationality: Input should be a valid string`
- `missing_fields: Value error, unknown missing_fields entries: ['nationality']; allowed=['annual_income_band', 'occupation_category', 'residential_address.pincode']`

**extractor@1.0.0 / deepseek-r1 / schema_violation** - GS-18 (high_risk_jurisdiction); repaired by reprompt_with_errors

- `applicant.residential_address.state: Input should be a valid string`

**extractor@1.0.0 / gpt-oss-20b / schema_violation** - GS-22 (out_of_scope); repaired by reprompt_with_errors

- `applicant.nationality: String should have at least 2 characters`

**extractor@1.0.0 / gpt-oss-20b / wrong_content** - GS-05 (nri); repaired by -

- `{"precision": 0.9231, "recall": 0.96, "f1": 0.9412, "tp": 24, "fp": 2, "fn": 1, "mismatched_fields": ["applicant.occupation_category"]}`

**extractor@1.0.0 / qwen3-14b / wrong_content** - GS-11 (ambiguous_name); repaired by -

- `{"precision": 0.92, "recall": 0.92, "f1": 0.92, "tp": 23, "fp": 2, "fn": 2, "mismatched_fields": ["applicant.annual_income_band", "doc[passport/applicant#1].name"]}`

**risk@1.0.0 / deepseek-r1 / wrong_content** - GS-18 (high_risk_jurisdiction); repaired by -

- `{"pred_category": "high", "gold_category": "high", "category_correct": true, "flags_tp": 1, "flags_fp": 0, "flags_fn": 1, "flags_exact": false, "updation_years_correct": true}`

**risk@1.0.0 / gpt-oss-20b / business_rule_violation** - GS-07 (pep_relative); repaired by reprompt_with_errors

- `<root>: Value error, flags ['pep_relative'] force risk_category=high`

**risk@1.0.0 / gpt-oss-20b / wrong_content** - GS-04 (medium_risk_business); repaired by -

- `{"pred_category": "medium", "gold_category": "medium", "category_correct": true, "flags_tp": 1, "flags_fp": 1, "flags_fn": 0, "flags_exact": false, "updation_years_correct": true}`

**risk@1.0.0 / qwen3-14b / business_rule_violation** - GS-07 (pep_relative); repaired by reprompt_with_errors

- `<root>: Value error, flags ['pep_relative'] force risk_category=high`

**risk@1.0.0 / qwen3-14b / wrong_content** - GS-04 (medium_risk_business); repaired by -

- `{"pred_category": "medium", "gold_category": "medium", "category_correct": true, "flags_tp": 1, "flags_fp": 1, "flags_fn": 0, "flags_exact": false, "updation_years_correct": true}`

**risk@1.1.0 / gpt-oss-20b / wrong_content** - GS-05 (nri); repaired by -

- `{"pred_category": "medium", "gold_category": "medium", "category_correct": true, "flags_tp": 1, "flags_fp": 1, "flags_fn": 0, "flags_exact": false, "updation_years_correct": true}`

**risk@1.1.0 / qwen3-14b / wrong_content** - GS-11 (ambiguous_name); repaired by -

- `{"pred_category": "medium", "gold_category": "low", "category_correct": false, "flags_tp": 0, "flags_fp": 1, "flags_fn": 0, "flags_exact": false, "updation_years_correct": false}`

**validator@1.0.0 / deepseek-r1 / schema_violation** - GS-24 (unmasked_pii_rekyc); repaired by reprompt_with_errors

- `case_ref: Field required`
- `decision: Field required`
- `reviewer_summary: Field required`

**validator@1.0.0 / deepseek-r1 / wrong_content** - GS-03 (address_mismatch); repaired by -

- `{"pred_decision": "approve", "gold_decision": "approve_with_conditions", "decision_correct": false, "rules_tp": 0, "rules_fp": 0, "rules_fn": 1, "severity_correct": 0, "rules_exact": false, "missed_rules": ["KYC-R08"], "extra_rules": []}`

**validator@1.0.0 / gpt-oss-20b / wrong_content** - GS-16 (foreign_national); repaired by -

- `{"pred_decision": "return_to_branch", "gold_decision": "approve", "decision_correct": false, "rules_tp": 0, "rules_fp": 1, "rules_fn": 0, "severity_correct": 0, "rules_exact": false, "missed_rules": [], "extra_rules": ["KYC-R05"]}`

**validator@1.0.0 / qwen3-14b / business_rule_violation** - GS-02 (clean_low_risk); repaired by reprompt_with_errors

- `<root>: Value error, decision must be approve_with_conditions for the listed violations, got approve`

**validator@1.0.0 / qwen3-14b / wrong_content** - GS-04 (medium_risk_business); repaired by -

- `{"pred_decision": "refer_to_compliance", "gold_decision": "approve", "decision_correct": false, "rules_tp": 0, "rules_fp": 1, "rules_fn": 0, "severity_correct": 0, "rules_exact": false, "missed_rules": [], "extra_rules": ["KYC-R09"]}`

**note@1.0.0 / deepseek-r1 / wrong_content** - GS-03 (address_mismatch); repaired by -

- `{"rubric_score": 0.8333, "decision_copied": 1, "action_coverage": 1, "action_owner_due": 0, "customer_safe": 1, "addresses_customer": 1, "checker_cites_rules": 1}`
