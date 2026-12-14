# SPEC: CrossWave (var-wayfinder)

*SI 507 capstone. Tests: `pytest` (56, offline). Data counts below are from the committed derived files.*

## 1. What the system claims to do

CrossWave answers one question for two social-science surveys, the **General Social Survey
(GSS, 1972-2016 cumulative)** and the **Panel Study of Income Dynamics (PSID, 1968-2023)**:
*for concept X, which variables measure it, in which years, and which year ranges are safe to pool?*

- **Input:** a text query (concept or label words); one or two chosen variables.
- **Output:** (a) matching variables grouped by dataset, each tagged `direct` (label match),
  `lineage` (found by following the PSID wave chain) or `concept` (shared curated concept);
  (b) for a variable, its full wave lineage and the documented methodological breaks inside its
  year range; (c) for a variable pair, the overlap window, poolable segments split at breaks, a
  verdict in `safe < unverified < caution < unsafe`, the reasons with citations, an optional
  curated recode map, and a CSV / pandas-snippet export.
- It works on **metadata only** (labels, years, codes). It never reads respondent data or computes estimates.

**Guarantees:** every `caution`/`unsafe` verdict names a registry break with a citation; `safe` is
returned only when no registry break lies inside the pooled range *and* (for two distinct series) a
curated recode links them; unknown pairs are `unverified`, never `safe`; PSID lineage equals the
Cross-Year Index row (tested over all 12,534 series); search results are identical to a brute-force
scan of the same tokens (tested).

**Does not guarantee:** the break registry is incomplete (6 entries); `safe` means "no *known* break",
not "methodologically identical". Recode maps are hand-made for 4 concepts only, some lossy (see
`notes` in `data/curated/recodes.yaml`). Concept matching is token-based and noisy for PSID
family-file variables (labels are long hierarchies). Overlap is by **exact survey year**: GSS runs in
even years after 1996 and PSID in odd years after 1997, so the two share no year after 1996.
Time-invariant PSID variables (e.g. `ER32000`, sex) are listed under 2023 only, so they show no
overlap with GSS. The planned 2021-2024 GSS mode breaks are not applicable: the available GSS file ends in 2016.

## 2. Data contract

| Source | Where from | Fields used | Cleaning / transformation | Assumptions |
|---|---|---|---|---|
| GSS 1972-2016 cumulative, Stata (ICPSR 36797) | `data/raw/gss/*.dta` (ICPSR download, not committed) | variable name, label, value labels, `year` | read in 5,000-row chunks; a variable's `years` = years with any non-missing value; never-asked variables dropped; names lowercased | non-missing in a year means it was asked that year; mnemonics stable across years |
| PSID Cross-Year Index `psid.xlsx` | PSID Data Center (public) | `TYPE`, `TEXT`, `Y1968..Y2023` cells | keep `INDIVIDUAL` and `FAMILY PUBLIC` rows (restricted rows dropped); each row = one series; blank cell = not asked; waves sorted by year | one row is one question series; an ER/V name appears in one series only (verified: 92,144 wave-variables, 0 duplicates) |
| PSID Individual file labels `IND2023ER.do` | PSID zip (public) | `label variable ER... "..."` | whitespace collapsed; family-file variables fall back to the Cross-Year `TEXT` hierarchy | labels may reword across waves (HEAD to REFERENCE PERSON, 2017) |
| `data/curated/breaks.yaml` | hand-curated from the GSS codebook (PDF pp. 11, 13, App. A) and PSID labels | dataset, year, kind, severity, citation | loaded to `Break` objects; empty citation rejected | registry incomplete by design |
| `data/curated/concepts.yaml`, `recodes.yaml` | hand-curated, checked against the GSS value labels and `IND2023ER_codebook.pdf` | synonyms; GSS code to PSID code maps | each recode map must cover every GSS code exactly (validated at load) | 11 concepts; 4 recode maps |

Derived JSON (`data/derived/`) is committed so tests and the app run offline: 5,877 GSS variables
(31 years), 12,534 PSID series, 92,144 PSID wave-variables, 98,021 variables in the catalog.

## 3. DS&A decision

**Chosen:** a from-scratch typed `Graph` (Variable and Concept vertices; `NEXT_WAVE` and `MEASURES`
edges, reverse adjacency) plus a token `InvertedIndex`; `Coverage` is an immutable year set with
`&` and `split_at`. **Alternative:** the straightforward flat scan over a list of labels
(`baseline.py`), with label-guessing to find other waves.

| Operation (N variables, L tokens/label, W waves in a chain, B breaks) | Chosen | Alternative |
|---|---|---|
| Build | O(N·L + E) | O(N) |
| Search a query | O(posting-list size) | O(N·L), or O(N·q) pre-tokenized |
| Lineage of one variable | O(W) | O(N) per guess, and misses renamed waves |
| Overlap + break check | O(W + B) | not supported |

**Why it matters (correctness, not only speed).** Query `relation reference person`: the flat scan
returns **4** variables (the 2017+ wording); the graph returns the whole **43-wave** series back to
1968 (`ER30003`, "RELATIONSHIP TO HEAD 68"), because it follows `NEXT_WAVE` edges. Label-guessing
(digits stripped) found 83 waves where the graph found 160 across four series
(`docs/benchmark.md`). Second case: GSS `educ` paired with PSID `ER30010` overlaps 1972-1996; the
planner splits GSS at the 1975 and 1977 sample-design breaks into 1972-74 | 1975-76 | 1977-96 and
returns `caution` with citations, where a flat range would be reported as one poolable block.

**Scale evidence** (`scripts/benchmark.py`, 50 two-token queries, results verified equal):

| N | index (ms) | scan, re-tokenizing (ms) | scan, pre-tokenized (ms) | speedup vs pre-tokenized |
|---|---|---|---|---|
| 1,000 | 0.12 | 160.5 | 1.5 | 13x |
| 5,000 | 0.34 | 814.8 | 8.2 | 24x |
| 98,021 | 6.85 | 16,673.9 | 332.8 | 49x |

Honest reading: the index's advantage grows with N, but a pre-tokenized scan is still only ~0.3 s for
50 queries on the full catalog. The speed gain is a constant-to-linear factor; the lineage and
break-aware planning are the part the alternative cannot do. `tests/test_scaling.py` (marked `slow`)
asserts the index is at least 5x faster than the scan on the full catalog.

## 4. Falsification line

"If graph lineage for any PSID series returns ER names that differ from that series' row in the
Cross-Year Index, **or** the planner returns `safe` for any year range that spans a break in
`breaks.yaml`, **or** a variable pair with no overlapping years or no curated equivalence is not
`unverified`, the system does not meet its spec." Checked by `test_lineage_matches_crosswalk`,
`test_range_spanning_break_never_safe` (every straddling GSS year pair, >50 cases) and
`test_no_overlap_is_unverified` / `test_unknown_pair_is_unverified`.

## 5. Modules and classes

`models.py` (Coverage, Variable, Concept, Break; invariants in docstrings), `graph.py` (Vertex,
Graph), `index.py`, `baseline.py`, `catalog.py` (Catalog, SearchHit), `planner.py` (PoolingPlan),
`recodes.py` (RecodeMap), `export.py`, `ingest_gss.py`, `ingest_psid.py`; interface
`app/streamlit_app.py` (Concept search, Variable detail, Pooling planner, Insight).
