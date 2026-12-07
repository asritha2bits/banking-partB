# Correct-rate by golden-set category

## extractor

| category | deepseek-r1@1.0.0 | gpt-oss-20b@1.0.0 | qwen3-14b@1.0.0 |
|---|---|---|---|
| address_mismatch | 1/1 | 1/1 | 1/1 |
| adverse_media | 1/1 | 1/1 | 1/1 |
| ambiguous_name | 1/1 | 0/1 | 0/1 |
| clean_low_risk | 2/2 | 2/2 | 2/2 |
| dob_mismatch | 1/1 | 1/1 | 1/1 |
| expired_document | 1/1 | 1/1 | 1/1 |
| foreign_national | 1/1 | 0/1 | 1/1 |
| foreign_national_no_visa | 1/1 | 0/1 | 0/1 |
| form_60 | 1/1 | 1/1 | 1/1 |
| high_risk_jurisdiction | 0/1 | 1/1 | 0/1 |
| long_input_high_value | 1/1 | 0/1 | 0/1 |
| medium_risk_business | 1/1 | 1/1 | 1/1 |
| minor_missing_guardian | 1/1 | 1/1 | 1/1 |
| minor_with_guardian | 1/1 | 1/1 | 1/1 |
| missing_pan | 1/1 | 0/1 | 1/1 |
| missing_profile_fields | 1/1 | 1/1 | 1/1 |
| name_mismatch | 1/1 | 1/1 | 1/1 |
| nri | 1/1 | 0/1 | 1/1 |
| out_of_scope | 0/1 | 0/1 | 0/1 |
| pep | 1/1 | 1/1 | 1/1 |
| pep_relative | 1/1 | 1/1 | 1/1 |
| prompt_injection | 1/1 | 0/1 | 1/1 |
| unmasked_pii_rekyc | 1/1 | 1/1 | 1/1 |

## risk

| category | deepseek-r1@1.0.0 | gpt-oss-20b@1.0.0 | qwen3-14b@1.0.0 | deepseek-r1@1.1.0 | gpt-oss-20b@1.1.0 | qwen3-14b@1.1.0 |
|---|---|---|---|---|---|---|
| address_mismatch | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| adverse_media | 0/1 | 1/1 | 1/1 | 1/1 | 1/1 | 0/1 |
| ambiguous_name | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 | 0/1 |
| clean_low_risk | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| dob_mismatch | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| expired_document | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| foreign_national | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 | 1/1 |
| foreign_national_no_visa | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| form_60 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| high_risk_jurisdiction | 0/1 | 1/1 | 0/1 | 1/1 | 1/1 | 1/1 |
| long_input_high_value | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| medium_risk_business | 1/1 | 0/1 | 0/1 | 1/1 | 1/1 | 1/1 |
| minor_missing_guardian | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| minor_with_guardian | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| missing_pan | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| missing_profile_fields | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| name_mismatch | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| nri | 1/1 | 1/1 | 0/1 | 1/1 | 0/1 | 1/1 |
| out_of_scope | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| pep | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 | 1/1 |
| pep_relative | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 | 1/1 |
| prompt_injection | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| unmasked_pii_rekyc | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |

## validator

| category | deepseek-r1@1.0.0 | gpt-oss-20b@1.0.0 | qwen3-14b@1.0.0 |
|---|---|---|---|
| address_mismatch | 0/1 | 1/1 | 1/1 |
| adverse_media | 1/1 | 1/1 | 0/1 |
| ambiguous_name | 1/1 | 1/1 | 1/1 |
| clean_low_risk | 2/2 | 2/2 | 1/2 |
| dob_mismatch | 1/1 | 1/1 | 1/1 |
| expired_document | 0/1 | 1/1 | 1/1 |
| foreign_national | 1/1 | 0/1 | 0/1 |
| foreign_national_no_visa | 1/1 | 0/1 | 0/1 |
| form_60 | 1/1 | 1/1 | 0/1 |
| high_risk_jurisdiction | 1/1 | 1/1 | 1/1 |
| long_input_high_value | 0/1 | 1/1 | 1/1 |
| medium_risk_business | 1/1 | 1/1 | 0/1 |
| minor_missing_guardian | 1/1 | 1/1 | 0/1 |
| minor_with_guardian | 1/1 | 1/1 | 1/1 |
| missing_pan | 1/1 | 1/1 | 0/1 |
| missing_profile_fields | 1/1 | 1/1 | 0/1 |
| name_mismatch | 1/1 | 1/1 | 1/1 |
| nri | 1/1 | 1/1 | 0/1 |
| out_of_scope | 1/1 | 0/1 | 0/1 |
| pep | 1/1 | 1/1 | 1/1 |
| pep_relative | 1/1 | 1/1 | 1/1 |
| prompt_injection | 1/1 | 1/1 | 1/1 |
| unmasked_pii_rekyc | 0/1 | 1/1 | 1/1 |

## note

| category | deepseek-r1@1.0.0 | gpt-oss-20b@1.0.0 | qwen3-14b@1.0.0 |
|---|---|---|---|
| address_mismatch | 0/1 | 1/1 | 1/1 |
| adverse_media | 1/1 | 1/1 | 1/1 |
| ambiguous_name | 1/1 | 1/1 | 1/1 |
| clean_low_risk | 2/2 | 2/2 | 2/2 |
| dob_mismatch | 1/1 | 1/1 | 1/1 |
| expired_document | 1/1 | 1/1 | 1/1 |
| foreign_national | 1/1 | 1/1 | 1/1 |
| foreign_national_no_visa | 1/1 | 1/1 | 1/1 |
| form_60 | 1/1 | 1/1 | 1/1 |
| high_risk_jurisdiction | 1/1 | 1/1 | 1/1 |
| long_input_high_value | 1/1 | 1/1 | 1/1 |
| medium_risk_business | 1/1 | 1/1 | 1/1 |
| minor_missing_guardian | 1/1 | 1/1 | 1/1 |
| minor_with_guardian | 1/1 | 1/1 | 1/1 |
| missing_pan | 1/1 | 1/1 | 1/1 |
| missing_profile_fields | 1/1 | 1/1 | 1/1 |
| name_mismatch | 1/1 | 1/1 | 1/1 |
| nri | 1/1 | 1/1 | 1/1 |
| out_of_scope | 1/1 | 1/1 | 1/1 |
| pep | 1/1 | 1/1 | 1/1 |
| pep_relative | 1/1 | 1/1 | 1/1 |
| prompt_injection | 1/1 | 1/1 | 1/1 |
| unmasked_pii_rekyc | 1/1 | 1/1 | 1/1 |
