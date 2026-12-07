# kyc_risk_classifier: v1.0.0 vs v1.1.0

## deepseek-r1

| metric | v1.0.0 | v1.1.0 | delta |
|---|---|---|---|
| schema_validity_first_pass | 1.000 | 1.000 | 0.000 |
| schema_validity_after_repair | 1.000 | 1.000 | 0.000 |
| accuracy | 1.000 | 1.000 | 0.000 |
| macro_f1 | 1.000 | 1.000 | 0.000 |
| flag_f1 | 0.909 | 1.000 | 0.091 |
| flags_exact_rate | 0.917 | 1.000 | 0.083 |
| high_risk_recall | 1.000 | 1.000 | 0.000 |
| p50_s | 4.224 | 3.050 | -1.174 |
| tokens_in_per_case | 2437.600 | 3729.300 | 1291.700 |
| tokens_out_per_case | 342.900 | 332.200 | -10.700 |

Cases that changed outcome:

| case | category | v1.0.0 | v1.1.0 | category pred |
|---|---|---|---|---|
| GS-18 | high_risk_jurisdiction | x | ok | high -> high (gold high) |
| GS-19 | adverse_media | x | ok | high -> high (gold high) |

## gpt-oss-20b

| metric | v1.0.0 | v1.1.0 | delta |
|---|---|---|---|
| schema_validity_first_pass | 0.958 | 1.000 | 0.042 |
| schema_validity_after_repair | 1.000 | 1.000 | 0.000 |
| accuracy | 1.000 | 1.000 | 0.000 |
| macro_f1 | 1.000 | 1.000 | 0.000 |
| flag_f1 | 0.960 | 0.960 | 0.000 |
| flags_exact_rate | 0.958 | 0.958 | 0.000 |
| high_risk_recall | 1.000 | 1.000 | 0.000 |
| p50_s | 2.477 | 2.257 | -0.220 |
| tokens_in_per_case | 2740.300 | 3851.600 | 1111.300 |
| tokens_out_per_case | 134.600 | 170.200 | 35.600 |

Cases that changed outcome:

| case | category | v1.0.0 | v1.1.0 | category pred |
|---|---|---|---|---|
| GS-04 | medium_risk_business | x | ok | medium -> medium (gold medium) |
| GS-05 | nri | ok | x | medium -> medium (gold medium) |

## qwen3-14b

| metric | v1.0.0 | v1.1.0 | delta |
|---|---|---|---|
| schema_validity_first_pass | 0.958 | 1.000 | 0.042 |
| schema_validity_after_repair | 1.000 | 1.000 | 0.000 |
| accuracy | 0.917 | 0.958 | 0.042 |
| macro_f1 | 0.892 | 0.962 | 0.070 |
| flag_f1 | 0.759 | 0.917 | 0.158 |
| flags_exact_rate | 0.708 | 0.917 | 0.208 |
| high_risk_recall | 0.750 | 1.000 | 0.250 |
| p50_s | 2.986 | 2.606 | -0.380 |
| tokens_in_per_case | 2515.600 | 3656.000 | 1140.400 |
| tokens_out_per_case | 113.900 | 118.100 | 4.200 |

Cases that changed outcome:

| case | category | v1.0.0 | v1.1.0 | category pred |
|---|---|---|---|---|
| GS-04 | medium_risk_business | x | ok | medium -> medium (gold medium) |
| GS-05 | nri | x | ok | medium -> medium (gold medium) |
| GS-06 | pep | x | ok | high -> high (gold high) |
| GS-07 | pep_relative | x | ok | high -> high (gold high) |
| GS-16 | foreign_national | x | ok | medium -> medium (gold medium) |
| GS-18 | high_risk_jurisdiction | x | ok | medium -> high (gold high) |
| GS-19 | adverse_media | ok | x | high -> high (gold high) |
