# End-to-end pipeline (untethered)

| models | completed | decision acc | decision macro-F1 | risk acc | E2E correct | edge decision acc | p50 / p95 s | tokens in / out | cost / 1k cases |
|---|---|---|---|---|---|---|---|---|---|
| qwen3-14b | 100% | 71% | 0.718 | 100% | 54% | 71% | 15.1 / 21.2 | 14626 / 875 | $2.55 |
| deepseek-r1 | 88% | 71% | 0.695 | 92% | 71% | 43% | 78.3 / 134.0 | 14593 / 3054 | $14.15 |
| gpt-oss-20b | 100% | 88% | 0.883 | 96% | 75% | 86% | 23.2 / 41.9 | 15246 / 2048 | $0.40 |
