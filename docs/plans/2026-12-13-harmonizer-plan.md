# Harmonizer Implementation Plan

**Goal:** Streamlit app resolving health-variable crosswalks across PSID/BRFSS/MEPS via a weighted bipartite graph with Dijkstra path search.
**Spec:** `docs/design/2026-12-13-harmonizer-design.md`
**Branch:** `harmonizer` (fallback: tag `v1-var-wayfinder`)

## Global constraints
- Python 3.10; deps: pandas, openpyxl, pyyaml, pytest, streamlit.
- `pytest` green offline from a clean clone using only `metadata/`, `data/derived/`, `tests/fixtures/`.
- `data/raw/` gitignored. Derived extracts committed as `.csv.gz`.
- Variable uid: `"{SURVEY}:{CODE}"`, survey ∈ {PSID, BRFSS, MEPS}.
- Confidence ∈ (0.0, 1.0]. Sentinels per variable, never global.
- Every class docstring states its invariants.

## Review focus (inputs no task's happy path exercises)
1. Source variable absent from the graph → clear error, not KeyError (T3).
2. Target survey with no path at any depth → empty result + reason, never a fabricated edge (T3).
3. Microdata row where every composite input is a sentinel → `None`, not `False` (T5).
4. Threshold filter above every edge weight → empty, no crash (T3).
5. Construct with zero variables in a survey → matrix cell `missing`, not blank (T6).

## Tasks

**T1 Models** — `src/harmonizer/models.py`; `tests/test_models.py`
`SurveyVariable` (uid uniqueness, survey whitelist), `HealthConstruct` (data_type + canonical
domain `validate()`), `AlignmentEdge` (0<w≤1, single-survey sources, non-empty), errors
`SchemaValidationError`, `BipartiteViolationError`.

**T2 Graph** — `graph.py`; `tests/test_graph.py`
`SchemaAlignmentGraph`: `add_variable`, `add_construct`, `add_edge`, `neighbors`,
`variables_for`, `constructs_for`, `__len__`, `__contains__`, `__getitem__`, `__iter__`.
Strict bipartiteness → `BipartiteViolationError`.

**T3 Crosswalk (Dijkstra)** — `crosswalk.py`; `tests/test_crosswalk.py`
`find_crosswalk(graph, source_uid, target_survey, min_confidence=0.0, max_hops=4) -> list[CrosswalkPath]`
maximizing ∏w via −Σln w. **Falsification test:** result confidence ≥ every path found by
exhaustive DFS enumeration on a random graph (50 seeds).

**T4 Mappings** — `metadata/schema_mappings.json`, `mappings.py`; `tests/test_mappings.py`
9 constructs × 3 surveys with real codes, value labels, per-variable sentinels, confidences,
recode specs, citations. Missing column → `SchemaValidationError`.

**T5 Recode** — `recode.py`; `tests/test_recode.py`
Sentinel sanitization, binary/ordinal/continuous coercion, composite OR.
**Falsification test:** no sentinel escapes into output across the full cross-product.

**T6 Coverage matrix** — `coverage.py`; `tests/test_coverage.py`
Single pass over `construct_to_vars` → exact / composite / proxy / missing per cell.

**T7 Ingest** — `ingest/{brfss,meps,psid}.py`, `scripts/build_derived.py`; `tests/test_ingest.py`
BRFSS fixed-width (only needed colspecs), MEPS xlsx, PSID xlsx → `data/derived/*.csv.gz`.

**T8 Prevalence + export** — `prevalence.py`, `export.py`; `tests/test_prevalence.py`
Weighted prevalence per survey/construct with demographic filters; CSV + pandas snippet.

**T9 Baseline + benchmark** — `baseline.py`, `scripts/benchmark.py`; `tests/test_scaling.py`
Pairwise-dict alternative; show it fails the PSID→CostBarrier case and scales worse.

**T10 Streamlit** — `app/streamlit_app.py`; `tests/test_app_smoke.py` (AppTest)

**T11 Docs** — SPEC.md, AI_LOG.md, README.md, clean-clone verification, merge to `main`.
