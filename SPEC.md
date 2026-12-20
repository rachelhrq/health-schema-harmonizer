# SPEC: Cross-Survey Health Schema Harmonizer

*SI 507 capstone · Rachel Huang · tests: `pytest` (341, offline). Every count below was
measured from the committed extracts, not estimated.*

## 1. What the system claims to do

An interactive data harmonization and exploratory analytics application, built in Python and
Streamlit, that resolves schema discrepancies across four nationally representative U.S.
health surveys — **PSID**, **BRFSS**, **MEPS** and **NHIS** — and across four survey years
(2017, 2019, 2021, 2023), by modelling survey variables and canonical health concepts as a
**weighted graph**: alignment edges between variables and concepts, directed derivation edges
between concepts, and lineage edges from a variable to its successor in the next wave.

**Inputs**

1. Structured variable metadata and harmonization rules (`metadata/schema_mappings.json`)
   derived from the official PSID, BRFSS, MEPS and NHIS codebooks: 11 constructs (9 health
   constructs plus 2 age constructs), 164 variable-in-wave nodes (49 current-wave and 115
   earlier-wave), 39 alignment edges, 1 derivation edge, 115 lineage edges, 3 documented gaps.
   Study-level facts per survey and wave (frame, unit, mode, weight, comparability notes) are
   in `metadata/study_metadata.json`.
2. Public-use respondent microdata extracts in `data/derived/`, built from the raw downloads
   by `scripts/build_derived.py`.
3. User queries through the Streamlit interface: a source variable (found by text search,
   area and survey filters, and sorting; optionally from an earlier wave), target survey, minimum confidence threshold, search depth, topic, and age/sex
   filters.

**Outputs**

1. Ranked cross-survey variable crosswalks with path confidence in (0, 1], the question
   wording on both sides, and the transformation notes for every edge traversed.
2. A survey coverage and blind-spot matrix marking each (construct, survey) cell *exact*,
   *composite*, *proxy* or *missing*, with the evidence for each documented gap.
3. Harmonized prevalence per survey, computed live over respondent microdata with each
   survey's own final weight, plus a downloadable harmonized CSV and a pandas recoding
   snippet (a skeleton for routes that include a derivation).
4. A **series over time** per topic and survey: the variable in each wave, the confidence of
   every link, breaks flagged below 0.8 with what changed, and the study note for each wave.
5. **Survey islands**: groups of variables connected through shared concepts at a chosen
   confidence threshold.

6. A **route diagram** and confidence chart for the best route into each survey, for every
   reachable variable, or for one survey, with a ruler naming each confidence range.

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
- Respondent microdata exists for 2023 only. Earlier waves are **metadata only**: variable
  names, labels and lineage confidence, taken from each year's codebook. Their value codes
  were not diffed against 2023 unless a lineage note says so, which is why same-name links are
  0.95 and not 1.0. Section 7 lists the documents that were not available.

## 2. Data contract

### 2.1 Sources

| Survey | File as distributed | Measured shape | Access |
|---|---|---|---|
| PSID 2023 | Data Center custom extract, `.xlsx` | 18 variables, individual records | psidonline.isr.umich.edu, **free account required** |
| BRFSS 2023 LLCP | `brfss_2023_data.asc`, fixed-width, 874 MB | **433,323 records**, 2,111 chars/record | cdc.gov/brfss, public |
| MEPS HC-251 | `meps_2023_hc251_data.xlsx`, 73 MB | **18,919 persons x 1,374 columns** | meps.ahrq.gov, public |
| NHIS 2023 Sample Adult | `nhis_2023_adult_data_csv.zip`, 4.6 MB | **29,522 adults x 647 columns** | cdc.gov/nchs/nhis, public |

Earlier waves (documentation only, in `data/raw/<survey>/<year>/`): BRFSS 2017 and 2019
codebooks, and the 2021 SAS layout; MEPS HC-201, HC-216, HC-233 codebooks and documentation;
NHIS 2019 and 2021 codebooks; PSID FAM2017ER and FAM2021ER codebooks and the Cross-Year Index.

**What ships in this repository.** The BRFSS and MEPS derived extracts are committed
(`brfss_sample.csv.gz` 2.0 MB, `meps_sample.csv.gz` 0.3 MB, `nhis_sample.csv.gz` 0.2 MB),
so the test suite and the app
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
NHIS: `SEX_A` `AGEP_A` `WTFA_A` `PHSTAT_A` `DIBEV_A` `HYPEV_A` `ASEV_A` `CHDEV_A` `MIEV_A`
`STREV_A` `HICOV_A` `MEDNG12M_A`. Every NHIS code and sentinel was read from the 2023
codebook; `WTFA_A` sums to 258,237,552, or 1.00x the U.S. adult population.

### 2.2 Cleaning and transformation

**Sentinel sanitization, per variable.** Non-response and inapplicable codes become `None`
before anything else. Sentinels are attached to each variable in the mapping table, never to
a survey as a whole, because the same integer means different things in different variables:
BRFSS `9` is "refused" for `DIABETE4` but the real 60–64 age band for `_AGEG5YR`. Observed
sets are PSID `0, 8, 9` (and `999998, 999999` for dollar amounts), BRFSS `7, 9` (`14` for
`_AGEG5YR`, `9` for `_HLTHPL1`), MEPS `-1, -7, -8, -15`, NHIS `7, 8, 9` (`97, 98, 99` for
`AGEP_A`).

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

A **weighted graph** held in adjacency lists, with three kinds of edge:

- **Alignment edges** (`var_to_constructs`, `construct_to_vars`): a bipartite link from a
  `SurveyVariable` (`BRFSS:DIABETE4`) to a `HealthConstruct` (`DiabetesDiagnosis`), carrying a
  confidence w in (0, 1] and a deterministic `recode_fn`.
- **Derivation edges**: directed, construct to construct, for conversions that only work one
  way (exact age to a five-year band; never back). Each carries the information kept as w.
- **Lineage edges**: a variable to its successor in the next wave of the same survey
  (`MEPS:DIABDX@2017 → MEPS:DIABDX_M18@2019`). Walked backward only when marked reversible.

Search is **best-first (modified Dijkstra)** maximizing the multiplicative path confidence
∏wᵢ, equivalently minimizing −Σ ln wᵢ. Every wᵢ ≤ 1, so each −ln wᵢ ≥ 0 and Dijkstra's
optimality argument holds unchanged. The search state is `(node, alignment_and_derivation_hops,
lineage_steps)`, so crossing surveys (`max_hops`) and crossing years (`max_lineage`) spend
separate budgets and a route that is optimal within them is never discarded.

### 3.2 Alternatives considered

1. **A flat construct dictionary**, `construct → survey → [variables]`, implemented as
   `FlatConstructIndex` in `src/harmonizer/baseline.py`. This is the realistic rival: one
   entry per variable (so it scales like the graph) and an O(1) lookup for any pair sharing a
   construct. It is built from the same graph.
2. **Hardcoded pairwise mapping dictionaries**, one per ordered survey pair, `PairwiseMappingTable`
   in the same module. This is the design most people reach for first.

### 3.3 Why the choice affects correctness and performance

**Where the flat dictionary wins.** For two variables that share a construct it is a single
dictionary lookup against a heap-driven search, and it is simpler. Over the 575 reachable
(source variable, target variable) pairs in the current graph, it returns 140 directly.

**What only the graph can answer** (`python scripts/graph_share.py`):

| Rival | Pairs the rival misses | Share of 575 |
|---|---|---|
| flat construct dictionary | 435 | 75.7% |
| flat dictionary that also keeps a successor table per variable (follows lineage) | **52** | **9.0%** |
| v2 graph (three surveys, one year) against the flat dictionary | 4 of 72 | 5.6% |

The first row is large mostly because the flat dictionary knows nothing about waves, and that
is not a fair fight: a dictionary keyed by (survey, wave) with a successor table would follow
lineage too. The second row is the honest number. What remains needs a **bridge** through a
third survey (12 pairs), a **derivation** (3), a **bridge plus lineage** (29) or a
**derivation plus lineage** (8): routes that combine two kinds of step. The graph handles every
combination with one search; the flat design would need a purpose-built chain for each.

**A correctness case from v2 that still holds.** The 2023 PSID family questionnaire contains
no item about forgoing care because of cost (zero matches in the PSID Cross-Year Index for
afford, cost-of-care and unmet-need). Neither dictionary has a rule from any PSID variable to
`CostBarrierToCare`. The graph routes

```
PSID:ER84931 → HealthInsuranceStatus → BRFSS:MEDCOST1 → CostBarrierToCare → MEPS:AFRDCA42
```

at confidence 0.55 × 0.35 × 0.95 × 0.90 = 0.165, labels it a proxy, and reports the unit
mismatch. `test_baseline_fails_the_psid_cost_barrier_case` asserts both halves. A
derivation case: `PSID:ER35104 → AgeYears → AgeBand5 → BRFSS:_AGEG5YR`, which exists only
because exact age can be coarsened to a band; `test_band_to_years_has_no_route` pins that the
reverse does not.

**Structural scalability.** With S surveys the pairwise design needs S(S−1) tables; the graph
and the flat dictionary need one entry per variable. Adding a survey to the graph costs
O(|U_new|) edges into existing construct nodes.

**Complexity.** |U| variable-in-wave nodes, |V| constructs, |E| edges of all three kinds, N
microdata rows, d̄ mean degree, L the lineage budget.

| Operation | Graph (chosen) | Flat construct dictionary | Pairwise dictionaries |
|---|---|---|---|
| Index construction | O(\|U\| + \|V\| + \|E\|) | O(\|U\| + \|E\|) | O(S²·\|V\|) |
| Direct crosswalk (shared construct) | O(deg(u)·d̄) | **O(1)** | **O(1)** when the pair exists |
| Bridge, derivation or lineage route | O((\|V\|+\|U\|+\|E\|)·L log) best-first | not answerable | not answerable |
| Coverage / gap matrix | O(\|V\| + \|E\|) single pass | O(\|V\| + \|E\|) | O(S²·\|V\|) |
| Islands (components) | O(\|E\|·α(\|U\|)) union-find | same, if built | O(S²·\|V\|) |
| Microdata harmonization | O(N) streaming `recode_fn` | O(N) | O(N) per authored pair |

Measured on the real catalogue (164 variable-in-wave nodes, 39 alignment edges): all
crosswalks resolve in 0.106 ms per query by graph search against 0.001 ms by pairwise
dictionary. The dictionaries are faster and answer fewer questions; `docs/benchmark.md` has
the full table and the synthetic scaling curve. The flat dictionary was not timed.

## 4. Object-oriented design and invariants

- **`SurveyVariable`** — immutable (`survey`, `code`, `label`, `question_text`,
  `value_labels`, `sentinels`, `unit_of_analysis`, `wave`).
  *Invariants:* `wave` is 2017, 2019, 2021 or 2023; `uid` is `"SURVEY:CODE"` for 2023 and
  `"SURVEY:CODE@WAVE"` otherwise, globally unique; equality and hashing are by `uid`, so
  metadata drift never splits one variable into two nodes and the same code in two waves is
  two nodes.
- **`HealthConstruct`** — (`construct_id`, `domain`, `data_type`, `description`,
  `ordinal_range`). *Invariant:* `data_type` is binary, ordinal or continuous; an ordinal
  construct declares its range; `validate()` is the single definition of the canonical domain.
- **`AlignmentEdge`** — (`source_vars`, `construct`, `confidence`, `notes`, `recode_fn`,
  `kind`). *Invariants:* 0 < confidence ≤ 1; `source_vars` is non-empty and single-survey;
  `recode_fn` output lies in the construct's canonical domain or is `None`.
- **`LineageEdge`** — (`source`, `target`, `confidence`, `notes`, `citation`, `reversible`,
  `kind`). *Invariants:* both variables are in one survey; `target.wave > source.wave`;
  0 < confidence ≤ 1; `is_break` is `confidence < 0.8`; search walks it backward only when
  `reversible`.
- **`DerivationEdge`** — (`source`, `target`, `confidence`, `notes`, `transform`).
  *Invariants:* the two constructs differ; 0 < confidence ≤ 1; there is no reverse edge unless
  one is declared.
- **`SchemaAlignmentGraph`** — both alignment adjacency dicts plus lineage and derivation
  indexes. *Invariants:* alignment is strictly bipartite and `connect()` raises
  `BipartiteViolationError` on a U→U or V→V pair; the only variable-to-variable edges are
  `LineageEdge`s within one survey, added through `add_lineage`; every cross-survey link goes
  through a construct.
- **`CrosswalkPath`** — *Invariants:* `node_uids` starts and ends at a variable and has
  `len(edges) + 1` entries; `confidence` equals the product of edge weights; `hops` counts
  alignment and derivation edges and `lineage_steps` counts lineage edges, so `is_direct` is
  true only for exactly two alignment edges and nothing else.
- **`Series`** — one survey's variable across waves, oldest first. *Invariants:* waves strictly
  increase; `confidence` is the product of link confidences; `breaks` are exactly the links
  below 0.8.

## 5. Falsification line

> If `find_crosswalk(graph, source_var, target_survey)` returns a target variable whose path
> confidence is strictly lower than another valid path to `target_survey` in the graph (over
> alignment, derivation and lineage edges, within the stated budgets), permits a
> `SurveyVariable → SurveyVariable` edge across two surveys or backward in time, bypassing a
> `HealthConstruct`, or produces a value outside the construct's canonical domain
> (for example a raw sentinel such as `9` or `-8` instead of `None`) when executing
> `recode_fn` on valid survey rows, the system violates its specification.

Each clause is a test that would fail on a plausible broken implementation:

| Clause | Test | How it discriminates |
|---|---|---|
| Not the best path | `test_dijkstra_matches_exhaustive_enumeration` and `..._with_derivations_and_lineage` | 50 random graphs each, every source x every target survey (and two target waves for the second); compares against brute-force enumeration of all simple paths over every edge type within the budgets. A first-match or greedy search fails both. |
| Variable→variable edge | `test_connect_still_rejects_variable_to_variable`, `test_lineage_must_stay_in_one_survey`, `test_lineage_must_move_forward_in_time` | `connect()` on two variables must raise `BipartiteViolationError`; a lineage edge across surveys or backward in time must raise `SchemaValidationError`. |
| Nothing changed for v2 | `test_v2_paths_unchanged` | Every original three-survey result is frozen in `tests/golden/v2_paths.json` and must reproduce exactly. |
| Sentinel escapes | `test_no_sentinel_escapes_any_recode` | Every edge fed the full cross-product of its documented codes and sentinels; every output must satisfy `construct.validate`. |

## 6. What the system found

Weighted estimates, adults 18 and over, 2023 data year, each survey using its own final
weight (`docs/findings.md`, regenerated by `python scripts/build_derived.py --summary`):

| Construct | PSID | BRFSS | MEPS | NHIS | max/min | Alignment |
|---|---|---|---|---|---|---|
| HealthInsuranceStatus | 89.9% | 93.7% | 92.7% | 92.5% | 1.04 | proxy / exact / exact / exact |
| SelfRatedHealth (mean 1-5) | 2.71 | 2.61 | 2.39 | 2.41 | 1.13 | exact / exact / exact / exact |
| AsthmaDiagnosis | 12.6% | 14.8% | 13.6% | 15.1% | 1.20 | exact / exact / exact / exact |
| HypertensionDiagnosis | 36.7% | 40.0% | 32.2% | 32.3% | 1.24 | exact / exact / exact / exact |
| OutOfPocketSpending (mean $) | 884 | — | 1,106 | — | 1.25 | proxy / missing / exact / missing |
| StrokeHistory | 3.5% | 4.2% | 3.8% | 3.0% | 1.39 | exact / exact / exact / exact |
| DiabetesDiagnosis | 14.8% | 13.8% | 11.7% | 9.8% | 1.50 | exact / exact / exact / exact |
| **CoronaryHeartDisease** | **4.6%** | **8.1%** | **6.3%** | **5.9%** | **1.76** | **proxy** / composite / composite / composite |
| **CostBarrierToCare** | **—** | **9.6%** | **4.0%** | **6.3%** | **2.39** | **missing** / **exact** / **exact** / **exact** |

The two largest divergences have opposite causes, and that contrast is the finding.

**Coronary heart disease, 1.76x — predicted.** PSID asks only about heart attack and has no
angina or coronary-heart-disease item, so it measures a strict subset of what BRFSS and MEPS
measure. The mapping table already says so: that edge is weighted 0.70 and marked `proxy`,
against 0.95 composites elsewhere. The low confidence anticipated the gap before any
microdata was read.

**Cost barrier to care, 2.39x — not predicted.** All three edges are `exact` and all map
`1 → True, 2 → False`. Nothing in the schema is wrong. One difference the schema does not
represent is the reference period: BRFSS and NHIS ask about the past 12 months, MEPS about a
single interview round. That cannot be the whole explanation, because NHIS (6.3%) is still
well below BRFSS (9.6%) over the same 12 months. The wording also differs (BRFSS asks about
needing "to see a doctor", NHIS and MEPS about needing "medical care"), as do the sampling
frames and survey modes; this project does not separate those causes. Questions can be coded
identically and still not be comparable.

So alignment confidence is informative in one direction only. **A low score reliably warns
that a survey measures less than the construct; a high score does not establish that two
surveys measure the same thing.** A harmonizer that reported only confidence would rate the
cost-barrier questions as the safest in the catalogue and the CHD pair as the riskiest, and it
would have that exactly backwards on comparability. This system attaches the reference-period
note to the edge and surfaces it beside the estimate, and the Prevalence Explorer raises a
warning whenever estimates diverge by more than 1.5x regardless of how confident the
alignment is.

### 6.1 Multi-year findings

Lineage edges below 0.8 (breaks): MEPS 11, PSID 10, BRFSS 1, NHIS 0, out of 115. Each has a
reason in its note and a citation:

- **MEPS, every 2017 to 2019 link:** the AHRQ HC-201 documentation says the instrument design
  changed in Spring 2018 and 2017 data were transformed to conform to the previous design, with
  possible effects on trend analysis. Capped at 0.75. `DIABDX` to `DIABDX_M18` is 0.70: diabetes
  was asked of persons 18 and older before 2018 and of all ages after.
- **PSID, every 2019 to 2021 link:** PSID-2021 was the first wave with a web instrument
  (about 40% completed on the web). Capped at 0.75.
- **BRFSS `HLTHPLN1` to `_HLTHPLN`, 2019 to 2021:** a raw item (any health care coverage) became
  a calculated variable (any health insurance). Related, not identical: 0.70.
- **NHIS 2019, 2021, 2023:** question text and code sets identical for all ten mapped variables
  (only line wrapping differs), so all links are 1.0. The 2018 to 2019 redesign is outside the
  graph because 2017 documentation was not available.

## 7. Known gaps

- **Documents that were not available.** BRFSS 2021 has no codebook, overview or comparability
  document in `data/raw` (only the SAS layout, formats and data), so BRFSS 2021 nodes carry names
  and labels but not question wording, and the three BRFSS links into 2021 that changed name
  (`MEDCOST1`, `BPHIGH6`, `_HLTHPLN`) are scored 0.7 to 0.8 for that reason. PSID 2019 has no
  FAM2019ER codebook, so its numbers come from the Cross-Year Index alone. NHIS 2017 is not on
  the current NCHS pages, so NHIS series start in 2019.
- **NHIS has no out-of-pocket spending item.** Searched all 647 variable descriptions in the 2023
  Sample Adult codebook; only plan premiums and a categorical "problems paying medical bills".
- **Earlier-wave value codes were not diffed** against 2023 except where a lineage note says so.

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
