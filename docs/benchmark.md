# Benchmark

Catalog: 98,021 variables. 50 two-token queries; index and scan results verified equal.

| N | index (ms) | flat scan, re-tokenizing (ms) | flat scan, pre-tokenized (ms) | speedup vs pre-tokenized |
|---|---|---|---|---|
| 1,000 | 0.12 | 160.5 | 1.5 | 13x |
| 5,000 | 0.34 | 814.8 | 8.2 | 24x |
| 98,021 | 6.85 | 16673.9 | 332.8 | 49x |

## Lineage: graph walk vs label-guess scan

Starting from the latest wave of 4 PSID series (ER30003, ER30010, ER30004, ER30293):

| method | waves found | time (ms) |
|---|---|---|
| graph NEXT_WAVE walk | 160 | 0.10 |
| label-guess scan (digits stripped) | 83 | 393.9 |
