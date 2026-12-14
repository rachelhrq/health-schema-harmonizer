# SPEC: Cross-Survey Health Schema Harmonizer

*SI 507 capstone · Rachel Huang · tests: `pytest` (175, offline). Every count below was
measured from the committed extracts, not estimated.*

## 1. What the system claims to do

An interactive data harmonization and exploratory analytics application, built in Python and
Streamlit, that resolves schema discrepancies across three nationally representative U.S.
health surveys — **PSID**, **BRFSS** and **MEPS** — by modelling survey variables and
canonical health concepts as a **weighted bipartite graph**.

**Inputs**

1. Structured variable metadata and harmonization rules (`metadata/schema_mappings.json`)
   derived from the official PSID, BRFSS and MEPS codebooks across 9 canonical health
   constructs: 39 variables, 27 alignment edges, 2 documented gaps.
2. Public-use respondent microdata extracts in `data/derived/`, built from the raw downloads
   by `scripts/build_derived.py`.
3. User queries through the Streamlit interface: source variable, target survey, minimum
   confidence threshold, search depth, construct, and age/sex filters.

**Outputs**

1. Ranked cross-survey variable crosswalks with path confidence in (0, 1], the question
   wording on both sides, and the transformation notes for every edge traversed.
2. A survey coverage and blind-spot matrix marking each (construct, survey) cell *exact*,
   *composite*, *proxy* or *missing*, with the evidence for each documented gap.
3. Harmonized prevalence per survey, computed live over respondent microdata with each
   survey's own final weight, plus a downloadable harmonized CSV and a runnable pandas
   recoding snippet.

**Explicit non-claims and limitations**

- The system harmonizes variable schemas and coding categories. It does **not** calibrate
  survey weights across sampling frames (family-level PSID against person-level BRFSS and
  MEPS), and it does not link individual respondents across surveys.
- Where a survey lacks a direct measure, the system surfaces the highest-weight proxy edge
  and flags the mismatch rather than imputing a synthetic value.
- Weighted estimates use each survey's final analytic weight only. There is no design
  strata/PSU variance estimation, so the system reports point estimates and never a
  confidence interval or a significance test.
- "Exact" describes the *schema* alignment, not comparability of estimates. Section 6
  documents a case where two exact alignments differ by 2.4x.

## 2. Data contract

### 2.1 Sources

| Survey | File as distributed | Measured shape | Access |
|---|---|---|---|
| PSID 2023 | Data Center custom extract, `.xlsx` | 18 variables, individual records | psidonline.isr.umich.edu, **free account required** |
| BRFSS 2023 LLCP | `LLCP2023.ASC`, fixed-width, 874 MB | **433,323 records**, 2,111 chars/record | cdc.gov/brfss, public |
| MEPS HC-251 | `h251.xlsx`, 73 MB | **18,919 persons x 1,374 columns** | meps.ahrq.gov, public |

**What ships in this repository.** The BRFSS and MEPS derived extracts are committed
(`brfss_sample.csv.gz` 2.0 MB, `meps_sample.csv.gz` 0.3 MB), so the test suite and the app
run offline with no credentials. **PSID microdata is not committed**: PSID requires an
account and its conditions of use do not permit redistributing respondent data. PSID is
fully present in the schema layer — all 10 health variables mapped, cited and reachable in
the crosswalk finder and the coverage matrix — and a PSID column appears in the Prevalence
Explorer once a user with an account runs `python scripts/build_derived.py --psid` against
their own Data Center extract. Aggregate PSID estimates are not microdata, so they are
published in `docs/findings.md` and in section 6 below. The PSID results reported here were
computed from an extract built on 2026-12-13 (27,295 individual records, 9,375 reference
persons).

**Fields used.** PSID individual file: `ER30001` `ER30002` `ER32000` `ER35101` `ER35102`
`ER35103` `ER35104` `ER35265`. PSID family file: `ER84520` `ER84721` `ER84555` `ER84561`
`ER84572` `ER84577` `ER84587` `ER84931` `ER84943` `ER85747`.
BRFSS: `GENHLTH` `DIABETE4` `BPHIGH6` `ASTHMA3` `CVDINFR4` `CVDCRHD4` `CVDSTRK3` `_HLTHPL1`
`MEDCOST1` `_AGEG5YR` `SEXVAR` `_LLCPWT` `_STATE`.
MEPS: `DUPERSID` `RTHLTH53` `DIABDX_M18` `HIBPDX` `ASTHDX` `MIDX` `CHDDX` `ANGIDX` `STRKDX`
`INSCOV23` `AFRDCA42` `TOTSLF23` `AGE23X` `SEX` `PERWT23F`.

### 2.2 Cleaning and transformation

**Sentinel sanitization, per variable.** Non-response and inapplicable codes become `None`
before anything else. Sentinels are attached to each variable in the mapping table, never to
a survey as a whole, because the same integer means different things in different variables:
BRFSS `9` is "refused" for `DIABETE4` but the real 60–64 age band for `_AGEG5YR`. Observed
sets are PSID `0, 8, 9` (and `999998, 999999` for dollar amounts), BRFSS `7, 9` (`14` for
`_AGEG5YR`, `9` for `_HLTHPL1`), MEPS `-1, -7, -8, -15`.

**Canonical type coercion.**
- Binary constructs map strictly to `{True, False, None}`. BRFSS `DIABETE4` maps
  `{1 → True}`, `{2 gestational, 3 no, 4 pre-diabetes → False}`, `{7, 9 → None}`.
  PSID codes "No" as **5**, not 2; a naive `2 = No` assumption would turn every PSID negative
  into missing, and `test_psid_codes_no_as_five_not_two` pins this.
- Composite constructs evaluate logical OR across source variables (MEPS
  `CoronaryHeartDisease` = `MIDX == 1 or CHDDX == 1 or ANGIDX == 1`), returning `None` only
  when every constituent is missing.
- Ordinal (`SelfRatedHealth`) maps strictly to `{1, 2, 3, 4, 5, None}`, 1 Excellent to 5 Poor.
- Continuous (`OutOfPocketSpending`) maps to `float >= 0.0` or `None`.
- Every recode is wrapped by `domain_guarded`, so a value outside the construct's canonical
  domain becomes `None` structurally rather than by convention.

**Format assumptions.** Each extract must carry a header row matching the codes registered in
`schema_mappings.json`; a missing column raises `SchemaValidationError` at load time rather
than failing silently during a query. BRFSS field positions come from the CDC 2023 one-column
layout and were verified against the distributed file. PSID Data Center workbooks declare a
`synchVertical` attribute that openpyxl refuses to parse, so `sanitize_psid_xlsx` rewrites the
sheet XML before reading.

**Verification.** `scripts/build_derived.py` aborts unless the BRFSS weights sum to within
30% of the U.S. adult population; measured 254,138,025, or 0.99x.
`test_no_undocumented_codes_in_the_real_extracts` asserts that every value in every committed
extract is either a documented label or a declared sentinel.

## 3. DS&A decision

### 3.1 Chosen

A **weighted bipartite graph** G = (U, V, E) held in dual adjacency lists
(`var_to_constructs`, `construct_to_vars`). U holds `SurveyVariable` nodes
(`BRFSS:DIABETE4`), V holds `HealthConstruct` nodes (`DiabetesDiagnosis`), and each edge
carries a confidence w in (0, 1] and a deterministic `recode_fn`.

Search is **best-first (modified Dijkstra)** maximizing the multiplicative path confidence
∏wᵢ, equivalently minimizing −Σ ln wᵢ. Every wᵢ ≤ 1, so each −ln wᵢ ≥ 0 and Dijkstra's
optimality argument holds unchanged. Paths alternate partitions, resolving direct 2-hop
crosswalks (`u_src → construct → u_dst`) and 4-hop bridges
(`u_src → construct → u_bridge → construct → u_dst`) without ever storing a
variable-to-variable edge.

### 3.2 Alternative considered

**Hardcoded pairwise mapping dictionaries**: one nested dict per ordered survey pair
(`psid_to_brfss`, `psid_to_meps`, …) with linear scans to find a match. Implemented in
`src/harmonizer/baseline.py`, built automatically from the same graph so the comparison is
against the strongest version of it.

### 3.3 Why the choice affects correctness and performance

**Correctness — a case the alternative cannot resolve.** The 2023 PSID family questionnaire
contains no item about forgoing care because of cost; searching every 2023 variable in the
PSID Cross-Year Index for afford, cost-of-care and unmet-need returns zero matches. A
pairwise table therefore has no rule from any PSID variable to `CostBarrierToCare` and
returns nothing. The graph routes

```
PSID:ER84931 → HealthInsuranceStatus → BRFSS:MEDCOST1 → CostBarrierToCare → MEPS:AFRDCA42
```

at confidence 0.70 × 0.35 × 0.95 × 0.90 = 0.209, labels it a proxy, and reports the unit
mismatch. `test_baseline_fails_the_psid_cost_barrier_case` asserts both halves.

**Structural scalability.** With S surveys the pairwise design needs S(S−1) tables. Adding
NHANES to the graph costs O(|U_new|) edges into existing construct nodes and immediately
enables crosswalks to all S existing surveys.

**Complexity.** |U| variables, |V| constructs, |E| edges, N microdata rows, d̄_V mean
construct degree, m matched targets.

| Operation | Bipartite graph (chosen) | Pairwise dictionaries (alternative) |
|---|---|---|
| Index construction | O(\|U\| + \|V\| + \|E\|) | O(S²·\|V\|) |
| Single crosswalk lookup | O(deg(u)·d̄_V) 2-hop; O((\|V\|+\|E\|) log \|V\|) multi-hop | O(1) when the pair exists; fails, or O(S·\|V\|) scan for proxy discovery |
| Coverage / gap matrix | O(\|V\| + \|E\|) single pass | O(S²·\|V\|) cross-dictionary reconciliation |
| Microdata harmonization | O(N) streaming `recode_fn` | O(N) per authored pair |

Measured on the real catalogue (39 variables, 27 edges): every crosswalk resolves in 0.009 ms
per query by graph search against 0.001 ms by dictionary lookup. The dictionary is faster and
incomplete; `docs/benchmark.md` has the full table and the synthetic scaling curve.

## 4. Object-oriented design and invariants

- **`SurveyVariable`** — immutable (`survey`, `code`, `label`, `question_text`,
  `value_labels`, `sentinels`, `unit_of_analysis`).
  *Invariant:* `uid` = `"SURVEY:CODE"` is globally unique; equality and hashing are by `uid`,
  so metadata drift never splits one variable into two nodes.
- **`HealthConstruct`** — (`construct_id`, `domain`, `data_type`, `description`,
  `ordinal_range`). *Invariant:* `data_type` is binary, ordinal or continuous; an ordinal
  construct declares its range; `validate()` is the single definition of the canonical domain.
- **`AlignmentEdge`** — (`source_vars`, `construct`, `confidence`, `notes`, `recode_fn`,
  `kind`). *Invariants:* 0 < confidence ≤ 1; `source_vars` is non-empty and single-survey;
  `recode_fn` output lies in the construct's canonical domain or is `None`.
- **`SchemaAlignmentGraph`** — manages `nodes_u`, `nodes_v` and both adjacency dicts.
  *Invariant:* strict bipartiteness; `connect()` raises `BipartiteViolationError` on a U→U or
  V→V pair.
- **`CrosswalkPath`** — *Invariant:* `node_uids` alternates partitions and has `hops + 1`
  entries, so `hops` is even and at least 2; `confidence` equals the product of edge weights.

## 5. Falsification line

> If `SchemaAlignmentGraph.find_crosswalk(source_var, target_survey)` returns a target
> variable whose path confidence is strictly lower than another valid path to
> `target_survey` in the graph, permits a direct `SurveyVariable → SurveyVariable` edge
> bypassing a `HealthConstruct`, or produces a value outside the construct's canonical domain
> (for example a raw sentinel such as `9` or `-8` instead of `None`) when executing
> `recode_fn` on valid survey rows, the system violates its specification.

Each clause is a test that would fail on a plausible broken implementation:

| Clause | Test | How it discriminates |
|---|---|---|
| Not the best path | `test_dijkstra_matches_exhaustive_enumeration` | 50 random graphs x every source x every target survey; compares against brute-force enumeration of all simple alternating paths. A first-match or greedy search fails it. |
| Variable→variable edge | `test_variable_to_variable_edge_raises` | `connect()` on two variables must raise `BipartiteViolationError`. |
| Sentinel escapes | `test_no_sentinel_escapes_any_recode` | Every edge fed the full cross-product of its documented codes and sentinels; every output must satisfy `construct.validate`. |

## 6. What the system found

Weighted estimates, adults 18 and over, 2023 data year, each survey using its own final
weight (`docs/findings.md`, regenerated by `python scripts/build_derived.py --summary`):

| Construct | PSID | BRFSS | MEPS | max/min | Alignment |
|---|---|---|---|---|---|
| HealthInsuranceStatus | 89.9% | 93.7% | 92.7% | 1.04 | proxy / exact / exact |
| SelfRatedHealth (mean 1-5) | 2.71 | 2.61 | 2.39 | 1.13 | exact / exact / exact |
| AsthmaDiagnosis | 12.6% | 14.8% | 13.6% | 1.17 | exact / exact / exact |
| StrokeHistory | 3.5% | 4.2% | 3.8% | 1.17 | exact / exact / exact |
| HypertensionDiagnosis | 36.7% | 40.0% | 32.2% | 1.24 | exact / exact / exact |
| OutOfPocketSpending (mean $) | 884 | — | 1,106 | 1.25 | proxy / missing / exact |
| DiabetesDiagnosis | 14.8% | 13.8% | 11.7% | 1.27 | exact / exact / exact |
| **CoronaryHeartDisease** | **4.6%** | **8.1%** | **6.3%** | **1.76** | **proxy** / composite / composite |
| **CostBarrierToCare** | **—** | **9.6%** | **4.0%** | **2.39** | **missing** / **exact** / **exact** |

The two largest divergences have opposite causes, and that contrast is the finding.

**Coronary heart disease, 1.76x — predicted.** PSID asks only about heart attack and has no
angina or coronary-heart-disease item, so it measures a strict subset of what BRFSS and MEPS
measure. The mapping table already says so: that edge is weighted 0.70 and marked `proxy`,
against 0.95 composites elsewhere. The low confidence anticipated the gap before any
microdata was read.

**Cost barrier to care, 2.39x — not predicted.** Both edges are `exact`, at 0.95 and 0.90,
and both map `1 → True, 2 → False`. Nothing in the schema is wrong. The divergence is the
reference period, which the schema does not represent: BRFSS asks about the past 12 months,
MEPS about a single interview round. Two questions can be coded identically and still not be
comparable.

So alignment confidence is informative in one direction only. **A low score reliably warns
that a survey measures less than the construct; a high score does not establish that two
surveys measure the same thing.** A harmonizer that reported only confidence would rate the
cost-barrier pair as the safest in the catalogue and the CHD pair as the riskiest, and it
would have that exactly backwards on comparability. This system attaches the reference-period
note to the edge and surfaces it beside the estimate, and the Prevalence Explorer raises a
warning whenever estimates diverge by more than 1.5x regardless of how confident the
alignment is.

## 7. Known gaps

- **PSID has no `CostBarrierToCare` item.** Verified by searching every 2023 variable in the
  PSID Cross-Year Index; zero matches for afford, cost of care or unmet need.
- **BRFSS collects no dollar amounts**, so it cannot support `OutOfPocketSpending`.
- PSID `ER84931` measures whether *anyone in the family* is covered, so it cannot establish
  an individual's status. It is kept as a 0.55-confidence proxy and flagged on every path.
- PSID asks about heart attack but has no angina or coronary-heart-disease item, so
  `CoronaryHeartDisease` is under-counted there; the edge is weighted 0.70 to say so.
- PSID health items are asked of the reference person and spouse, and the family-file answers
  are merged onto every member of the family. The analytic frame is therefore restricted to
  reference persons (`ER35103 == 10`, 9,375 of 27,295 records); counting all rows would repeat
  one person's answer once per family member and weight each family by its size.
  `test_psid_counts_each_family_once_not_once_per_member` pins this.
- PSID `ER85747` is an imputed total that can fall below zero; spending has a non-negative
  canonical domain, so negative imputations read as missing rather than as negative spending.
- PSID `ER35104` codes a missing age as `999`. Age filters sanitise against each variable's
  declared sentinels, so a missing age is never treated as a 999-year-old respondent.
