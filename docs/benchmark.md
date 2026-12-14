# Benchmark

Catalog: 98,021 variables. 50 two-token queries; index and scan results verified equal.

| N | index (ms) | flat scan, re-tokenizing (ms) | flat scan, pre-tokenized (ms) | speedup vs pre-tokenized |
|---|---|---|---|---|
| 1,000 | 0.11 | 170.4 | 27.7 | 243x |
| 5,000 | 0.36 | 945.6 | 151.5 | 421x |
| 98,021 | 6.63 | 16555.0 | 3176.9 | 479x |

## Lineage: graph walk vs label-guess scan

Starting from the latest wave of 4 PSID series (ER30003, ER30010, ER30004, ER30293):

| method | waves found | time (ms) |
|---|---|---|
| graph NEXT_WAVE walk | 160 | 0.12 |
| label-guess scan (digits stripped) | 83 | 389.7 |
