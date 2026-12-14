# Design: Cross-Survey Health Schema Harmonizer

*SI 507 capstone · Rachel Huang · 2026-12-13 · supersedes var-wayfinder (tagged `v1-var-wayfinder`)*

This design is the user's own SPEC draft, corrected against the real data files. Section 9
lists every correction and why it was needed. Everything not listed there is unchanged.

## 1. What the system claims to do

An interactive harmonization and exploratory analytics app (Python + Streamlit) that resolves
schema discrepancies across three nationally representative U.S. health surveys — **PSID**,
**BRFSS**, **MEPS** — by modelling survey variables and canonical health concepts as a
**weighted bipartite graph**.

**Inputs**
1. Structured variable metadata and harmonization rules (`metadata/schema_mappings.json`)
   derived from official PSID, BRFSS and MEPS codebooks across 9 canonical health constructs.
2. Public-use respondent microdata extracts (`data/derived/{psid,brfss,meps}_sample.csv.gz`).
3. User queries via Streamlit: source variable code, target survey, minimum confidence
   threshold, canonical construct, demographic filters.

**Outputs**
1. Ranked cross-survey crosswalks with confidence scores (0.0–1.0), question wording
   comparisons and transformation notes.
2. A survey coverage and blind-spot matrix: exact matches, composite many-to-one mappings,
   missing/proxy variables.
3. Harmonized cross-survey prevalence rates computed live over respondent microdata, plus
   downloadable harmonized CSV extracts and Python recoding snippets.

**Explicit non-claims**
- Harmonizes variable schemas and coding categories. Does **not** perform survey-weight
  calibration across sampling frames (family-level PSID vs person-level BRFSS/MEPS), and does
  not link individual respondents across surveys.
- Where a survey lacks a direct measure, surfaces the highest-weight proxy edge and flags the
  unit mismatch rather than imputing synthetic values.
- Weighted prevalence uses each survey's own final weight without design strata/PSU variance
  estimation; point estimates only, no confidence intervals.

## 2. Data contract

### 2.1 Sources (all verified present on disk 2026-12-13)

| Survey | File | Shape | Access |
|---|---|---|---|
| PSID 2023 | Data Center custom extract (`.xlsx`) | ~82k individual records | psidonline.isr.umich.edu, free account |
| BRFSS 2023 LLCP | `LLCP2023.ASC` fixed-width (874 MB) / `LLCP2023.XPT` (1.2 GB) | 433,323 respondents, 350 cols | cdc.gov/brfss, public |
| MEPS HC-251 | `h251.xlsx` (73 MB) | ~22k persons, **1374 cols** | meps.ahrq.gov, public |

**PSID variables** (verified against `IND2023ER.do` and the Cross-Year Index, 2026-12-13):

*Individual file:* `ER30001` 1968 interview number · `ER30002` person number · `ER32000` sex ·
`ER35101` 2023 interview number · `ER35102` sequence · `ER35103` relation to reference person ·
`ER35104` age · `ER35265` cross-sectional individual weight

*Family file:* `ER84520` general health status (RP) · `ER84721` general health status (spouse) ·
`ER84555` stroke · `ER84561` heart attack · `ER84572` hypertension · `ER84577` asthma ·
`ER84587` diabetes · `ER84931` health insurance, anyone in family covered ·
`ER84943` doctor/outpatient/dental spending · `ER85747` total health care cost (imputed)

**BRFSS:** `GENHLTH` `DIABETE4` `BPHIGH6` `ASTHMA3` `CVDINFR4` `CVDCRHD4` `CVDSTRK3`
`_HLTHPL1` `MEDCOST1` `_AGEG5YR` `SEXVAR` `_LLCPWT`

**MEPS:** `RTHLTH53` `DIABDX_M18` `HIBPDX` `ASTHDX` `MIDX` `CHDDX` `ANGIDX` `STRKDX`
`INSCOV23` `AFRDCA42` `TOTSLF23` `AGE23X` `SEX` `PERWT23F` `DUPERSID`

### 2.2 Cleaning, transformations, format assumptions

**Sentinel sanitization.** Survey-specific non-response and inapplicable codes are coerced to
`None` *per variable*, not globally, because the same integer is a valid response in one
variable and a sentinel in another (PSID `1` = excellent health but `8`/`9` = DK/refused).
Sentinel sets live in `schema_mappings.json` beside each variable:
- PSID: `8`, `9`, `98`, `99`, `9999998`, `9999999`, and `0` where the codebook marks it inapplicable
- BRFSS: `7`, `9`, `77`, `99`, and blank/`.`
- MEPS: `-1`, `-7`, `-8`, `-15` (also `-2`, `-9` where present)

**Canonical type coercion**
- Binary constructs (`DiabetesDiagnosis`, `HypertensionDiagnosis`, `AsthmaDiagnosis`,
  `CoronaryHeartDisease`, `StrokeHistory`, `HealthInsuranceStatus`, `CostBarrierToCare`)
  map strictly to `{True, False, None}`. Example: BRFSS `DIABETE4` maps
  `{1 → True}`, `{2 (gestational), 3 (no), 4 (pre-diabetes) → False}`, `{7, 9 → None}`.
- Composite constructs evaluate logical OR across source variables
  (MEPS `CoronaryHeartDisease` = `MIDX == 1 or CHDDX == 1 or ANGIDX == 1`), returning `None`
  only if every constituent input is `None`.
- Ordinal (`SelfRatedHealth`) maps strictly to `{1, 2, 3, 4, 5, None}`, 1 = Excellent … 5 = Poor.
- Continuous (`OutOfPocketSpending`) maps to `float >= 0.0` or `None`.

**Format assumptions.** Input extracts must contain a header row matching the variable codes
registered in `schema_mappings.json`. Missing columns raise `SchemaValidationError` at load
time rather than failing silently during queries.

## 3. DS&A decision

### 3.1 Chosen

**Weighted bipartite graph** G = (U, V, E) via dual adjacency lists
(`var_to_constructs: dict[str, list[AlignmentEdge]]`, `construct_to_vars: dict[str, list[AlignmentEdge]]`).
- U = `SurveyVariable` nodes, e.g. `BRFSS:DIABETE4`
- V = `HealthConstruct` nodes, e.g. `DiabetesDiagnosis`
- E = edges (u, v, w, recode_fn) with confidence w ∈ (0.0, 1.0] and a deterministic transform

**Traversal: best-first / modified Dijkstra** maximizing multiplicative path confidence
∏wᵢ, equivalently minimizing −Σ ln wᵢ (non-negative since wᵢ ≤ 1, so Dijkstra's optimality
holds). Resolves direct 2-hop crosswalks u_src → v_construct → u_dst and multi-hop proxy
paths that alternate partitions (u → v → u → v → u), which is how a variable measuring two
constructs bridges them while strict bipartiteness is preserved.

### 3.2 Alternative considered

**Hardcoded pairwise mapping dictionaries** — separate nested dicts for every ordered survey
pair (`psid_to_brfss`, `psid_to_meps`, `brfss_to_psid`, …) with linear scans to find matches.

### 3.3 Why it materially affects correctness and performance

1. **Transitive and best-proxy resolution.** A pairwise dict fails (KeyError / empty) whenever
   a pair was not hand-authored or the target lacks a 1:1 equivalent. Verified real case:
   **PSID has no cost-barrier-to-care question at all.** Querying PSID `ER84931` →
   `CostBarrierToCare` returns nothing in a pairwise dict; the graph finds
   `PSID:ER84931 → HealthInsuranceStatus → BRFSS:MEDCOST1 → CostBarrierToCare`
   via the w = 0.35 proxy edge, and reports it as a proxy with the confidence attached.
2. **Avoiding O(S²) rule explosion.** With S surveys, pairwise tables need S(S−1)
   dictionaries. Adding NHANES or NHIS to the bipartite graph costs only O(|U_new|) edges into
   existing construct nodes and immediately enables crosswalks to all S existing surveys.
3. **Complexity.** S surveys, |U| variables, |V| constructs, |E| edges, N microdata rows,
   d̄_V mean construct degree, m matched targets.

| Operation | Bipartite graph (chosen) | Pairwise dicts (alternative) |
|---|---|---|
| Graph / index construction | O(\|U\| + \|V\| + \|E\|) | O(S²·\|V\|) |
| Single crosswalk lookup | O(deg(u_src)·d̄_V) 2-hop; O((\|V\|+\|E\|) log \|V\|) multi-hop | O(1) if the pair exists; fails, or O(S·\|V\|) scan for proxy discovery |
| Coverage / gap matrix | O(\|V\| + \|E\|) single pass | O(S²·\|V\|) cross-dictionary reconciliation |
| Microdata harmonization | O(N) streaming `recode_fn` | O(N) per pre-authored pair |

## 4. OOD and invariants

- **`SurveyVariable`** — immutable metadata (`survey`, `code`, `label`, `question_text`,
  `value_labels: dict[int, str]`, `sentinels: frozenset[int]`).
  *Invariant:* `uid` = `f"{survey}:{code}"` is globally unique across the graph.
- **`HealthConstruct`** — canonical concept (`construct_id`, `domain`,
  `data_type: Literal["binary","ordinal","continuous"]`, `description`, `unit_of_analysis`).
- **`AlignmentEdge`** — weighted edge (`source_vars: tuple[SurveyVariable, ...]`, `construct`,
  `confidence: float`, `notes`, `recode_fn: Callable[[dict[str, Any]], Any]`).
  *Invariants:* 0.0 < confidence ≤ 1.0; all `source_vars` belong to the same survey;
  `recode_fn` output lies in the construct's canonical domain or is `None`.
- **`SchemaAlignmentGraph`** — manages `nodes_u`, `nodes_v`, adjacency dicts.
  *Invariant:* strict bipartiteness — edges connect U→V only; a U→U or V→V edge raises
  `BipartiteViolationError`.

## 5. Falsification line

> If `SchemaAlignmentGraph.find_crosswalk(source_var, target_survey)` returns a target variable
> whose path confidence is strictly lower than another valid path to `target_survey` in the
> graph, permits a direct `SurveyVariable → SurveyVariable` edge bypassing a `HealthConstruct`,
> or produces a value outside the construct's canonical domain (e.g. a raw sentinel such as
> `9` or `-8` instead of `None`) when executing `recode_fn` on valid survey rows, the system
> violates its specification.

Each clause is a test: `test_dijkstra_beats_exhaustive_enumeration`,
`test_direct_var_to_var_edge_raises`, `test_no_sentinel_escapes_recode`.

## 6. Interaction modes (≥3 required; all three exercise the graph)

1. **Crosswalk Finder** — source variable + target survey → ranked paths with confidence,
   question wording side by side, transformation notes. *(Dijkstra)*
2. **Coverage & Blind-Spot Matrix** — constructs × surveys grid: exact / composite / proxy /
   missing, from a single pass over `construct_to_vars`.
3. **Harmonized Prevalence Explorer** — construct + demographic filters → weighted prevalence
   per survey computed live over microdata, with CSV and pandas-snippet export.

## 7. Repo layout

```
SPEC.md  AI_LOG.md  README.md  requirements.txt
metadata/schema_mappings.json
data/raw/            (gitignored)
data/derived/        psid_sample.csv.gz, brfss_sample.csv.gz, meps_sample.csv.gz (committed)
src/harmonizer/      models.py graph.py crosswalk.py coverage.py recode.py mappings.py
                     microdata.py prevalence.py export.py baseline.py
src/harmonizer/ingest/  brfss.py meps.py psid.py
scripts/build_derived.py  scripts/benchmark.py
app/streamlit_app.py
tests/
```

## 8. Scope and fallback

Hard deadline **2026-12-20**. var-wayfinder is complete and tagged `v1-var-wayfinder`; if the
harmonizer is not finished and green by Dec 19, that tag is the submission. The harmonizer is
built on branch `harmonizer` and merged to `main` only when `pytest` is green from a clean clone.

Build order is derisked: schema layer and graph first (no new data needed), microdata second.

## 9. Corrections to the original SPEC draft

| # | Original | Corrected | Why |
|---|---|---|---|
| 1 | PSID `ER81770, ER81772, ER81775, ER81781, ER81793, ER81797, ER81809, ER81854, ER81872, ER81915` | The 18 codes in §2.1 | Verified: the originals are 2021 **income/wealth** variables. `ER81775` = "TOTAL FAMILY INCOME-2020", `ER81915` = "TOTAL CONSUMPTION", `ER81770` = "ACCURACY OF RP SOCIAL SECURITY-2020". None are health. |
| 2 | 9 constructs assumed present in all three surveys | PSID has **no** `CostBarrierToCare` variable | Searched the full 2023 Cross-Year Index: zero matches for afford/cost-of-care/unmet-need. Becomes the headline blind-spot finding and the multi-hop proxy demo. |
| 3 | `HealthInsuranceStatus` treated as person-level everywhere | PSID `ER84931` is **family-level** ("anyone in family covered") | Real unit mismatch; flagged on the edge, not silently pooled. Matches the spec's own non-claim about household vs person frames. |
| 4 | `OutOfPocketSpending` PSID = `ER81915` | `ER85747` (total health care cost, imputed), `ER84943` (doctor/outpatient/dental) | `ER81915` is total household consumption, not medical. |
| 5 | MEPS "N ≈ 20,000 records" | ~22k persons, **1374 columns** | Measured from `h251.xlsx`. |
| 6 | BRFSS weight `_LLCPWT` | `_LLCPWT` on the combined LLCP file; the Version-1 split file uses `_LCPWTV1`/`_LLCPWT2` | CDC 2023 variable layout. Ingest asserts which weight column it found. |
| 7 | Sentinel codes listed once per survey | Sentinels attached **per variable** in `schema_mappings.json` | A global set is wrong: `9` is a sentinel for BRFSS `DIABETE4` but a valid age band for `_AGEG5YR`. |
| 8 | "Public CSV extracts" | BRFSS ships fixed-width ASCII/XPT; MEPS ships `.xlsx`; PSID ships a Data Center `.xlsx` | Ingest modules convert each to committed `.csv.gz`, so graders run offline. |
