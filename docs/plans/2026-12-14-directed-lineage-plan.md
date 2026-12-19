# Directed Conversions and Multi-Year Lineage Implementation Plan

**Goal:** Extend the harmonizer with NHIS, directed construct-to-construct conversions, and 2017/2019/2021/2023 variable lineage, so that cross-survey and cross-year routes need graph search.

**Architecture:** Keep the bipartite variable/construct graph. Add two edge classes beside `AlignmentEdge`: `DerivationEdge` (construct -> construct, directed, coarsening only) and `LineageEdge` (variable@wave -> successor variable@wave, same survey). Dijkstra's state grows to `(uid, alignment_hops, lineage_steps)`; cost stays `-ln(confidence)`.

**Tech Stack:** Python >=3.10, pandas, pytest, Streamlit, pypdf (already in `requirements.txt`). No new dependencies.

**Spec:** `docs/design/2026-12-14-directed-graph-design.md`

## Global Constraints

- Microdata is 2023 only. Waves 2017, 2019, 2021 are metadata only (no recode functions, no microdata).
- `WAVES = (2017, 2019, 2021, 2023)`; `BASE_WAVE = 2023`; `SURVEYS = ("PSID", "BRFSS", "MEPS", "NHIS")`.
- Variable uids keep their v2 form for wave 2023 (`"BRFSS:DIABETE4"`); other waves are `"BRFSS:DIABETE3@2017"`.
- Derivations are coarsening only. No clinical-threshold derivations (no BP or HbA1c to diagnosis).
- Cross-survey links pass through constructs. The only variable-to-variable edges are `LineageEdge` within one survey.
- Every new variable name, code and lineage edge is checked against the codebook in `data/raw/` before it enters a JSON file, and carries a `citation`. Nothing from memory.
- `pytest` must pass offline from a clean clone; no network, no API keys, no PSID microdata required.
- No LLM, no Neo4j, no new service.
- v2 results must not change: Task 0 freezes them.

## Review Focus

1. A source variable that measures nothing in the target (with derivation and lineage edges present) returns `[]` and a `diagnose` sentence, never an exception. Pinned in Task 4.
2. A derivation cycle (`A -> B -> A`) or a lineage diamond must terminate and return each target once. Pinned in Task 4.
3. A series whose chain has a break below `BREAK_THRESHOLD` is flagged and its confidence is the product of its links; a variable with no lineage yields a one-point series, not an error. Pinned in Task 7.
4. A wave with no metadata (NHIS 2017 is not on current CDC pages) yields a shorter series, not a crash. Pinned in Task 7.
5. A fresh clone with no PSID or NHIS derived file: the app shows a warning for the missing survey and every other view still works. Pinned in Task 9.

## Prerequisites (status as of 2026-12-14)

Downloaded to `data/raw/` (gitignored): MEPS codebooks and docs for 2017 (HC-201), 2019 (HC-216), 2021 (HC-233); NHIS Sample Adult codebook and summary for 2019, 2021, 2023; NHIS 2023 `adult23csv.zip` (29,522 rows; the header contains `DIBEV_A HYPEV_A PHSTAT_A HICOV_A MEDNG12M_A CHDEV_A STREV_A MIEV_A ASEV_A AGEP_A SEX_A WTFA_A`).

Blocked on a browser download by the user (cdc.gov returns 403 to scripts): BRFSS codebooks, overview and comparability PDFs for 2017/2019/2021; NHIS 2019 redesign comparison PDF; NHIS 2017 documentation (archive). PSID 2017/2019/2021 codebooks and the Cross-Year Index need the user's login. Tasks 5 to 8's data entry for a survey starts only when its documents are in `data/raw/<survey>/<year>/`.

---

### Task 0: Freeze v2 behaviour

**Files:**
- Create: `scripts/freeze_v2.py`, `tests/golden/v2_paths.json`, `tests/test_v2_regression.py`

**Interfaces:**
- Produces: golden file listing, for every (source uid, other survey), the sorted `(target_uid, round(confidence, 6), hops)` from `find_crosswalk(graph, uid, survey, 0.0, 4)` on the unmodified v2 graph.

- [ ] **Step 1:** Write `scripts/freeze_v2.py` that builds the graph and writes the golden JSON. Run it once now, before any other change. Expected: 72 target entries in total.
- [ ] **Step 2:** Write `test_v2_paths_unchanged` in `tests/test_v2_regression.py`: rebuild paths and assert equality with the golden file, dropping any source or target whose survey is not in the golden file's survey set (so new surveys do not break it).
- [ ] **Step 3:** Run `pytest tests/test_v2_regression.py -v`. Expected: PASS.
- [ ] **Step 4:** Commit `test: freeze v2 crosswalk results`.

### Task 1: Wave-aware model and the two new edge types

**Files:**
- Modify: `src/harmonizer/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces: `BASE_WAVE: int`, `WAVES: tuple[int, ...]`, `BREAK_THRESHOLD = 0.8`, `SURVEYS` including `"NHIS"`; `SurveyVariable.wave: int = BASE_WAVE` (validated against `WAVES`) with `uid` = `"S:C"` when `wave == BASE_WAVE` else `"S:C@wave"`; `LineageEdge(source: SurveyVariable, target: SurveyVariable, confidence: float, notes: str, citation: str, reversible: bool = False)` with property `is_break -> bool` (`confidence < BREAK_THRESHOLD`); `DerivationEdge(source: HealthConstruct, target: HealthConstruct, confidence: float, notes: str, transform: Callable[[Any], Any])`.

- [ ] **Step 1:** Write failing tests: `test_uid_omits_base_wave`, `test_uid_includes_other_wave`, `test_unknown_wave_rejected`, `test_lineage_must_stay_in_one_survey`, `test_lineage_must_move_forward_in_time`, `test_lineage_confidence_bounds`, `test_lineage_is_break_below_threshold`, `test_derivation_rejects_self_loop`, `test_derivation_confidence_bounds`. Each asserts `SchemaValidationError` or the stated property value.
- [ ] **Step 2:** Run `pytest tests/test_models.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement the above as frozen dataclasses with invariants stated in docstrings. `SurveyVariable` equality and hashing stay by `uid`.
- [ ] **Step 4:** Run `pytest -q`. Expected: all pass (existing tests only break where they hard-code three surveys; update those assertions to `SURVEYS`).
- [ ] **Step 5:** Commit `feat(models): waves, lineage and derivation edges`.

### Task 2: Graph storage and the restated invariant

**Files:**
- Modify: `src/harmonizer/graph.py`
- Test: `tests/test_graph.py`

**Interfaces:**
- Consumes: `LineageEdge`, `DerivationEdge` from Task 1.
- Produces on `SchemaAlignmentGraph`: `add_lineage(edge: LineageEdge) -> LineageEdge` (registers both variables); `add_derivation(edge: DerivationEdge) -> DerivationEdge` (registers both constructs); `lineage_from(uid: str) -> list[LineageEdge]`; `lineage_to(uid: str) -> list[LineageEdge]`; `derivations_from(construct_id: str) -> list[DerivationEdge]`.

- [ ] **Step 1:** Write failing tests: `test_add_lineage_registers_nodes_and_indexes_both_directions`, `test_add_derivation_is_directed`, `test_connect_still_rejects_variable_to_variable` (the v2 falsification test must keep passing unchanged), `test_lineage_does_not_create_alignment_edges`.
- [ ] **Step 2:** Run them; expect FAIL.
- [ ] **Step 3:** Implement with three new adjacency dicts. Rewrite the class docstring invariant: variable-to-variable edges exist only as `LineageEdge`; all cross-survey alignment goes through constructs. `connect()` is unchanged.
- [ ] **Step 4:** Run `pytest tests/test_graph.py tests/test_v2_regression.py -q`. Expected: pass.
- [ ] **Step 5:** Commit `feat(graph): lineage and derivation storage`.

### Task 3: NHIS survey support (data, ingest, mappings)

**Files:**
- Create: `src/harmonizer/ingest/nhis.py`, `tests/test_nhis_ingest.py`
- Modify: `scripts/build_derived.py` (`--nhis`), `src/harmonizer/prevalence.py` (`WEIGHT_COLUMN`, `AGE_COLUMN`, `SEX_COLUMN`, `UNIVERSE_NOTE` entries for `"NHIS"`), `metadata/schema_mappings.json`, `tests/test_mappings.py`
- Create (output): `data/derived/nhis_sample.csv.gz`

**Interfaces:**
- Produces: `NHIS_FIELDS: tuple[str, ...]` and `extract_nhis(zip_path: Path) -> pd.DataFrame` reading `adult23.csv` from `data/raw/nhis/2023/adult23csv.zip`, keeping `NHIS_FIELDS`; raising `SchemaValidationError` if a declared column is absent.
- Weight column `WTFA_A`; age `AGEP_A`; sex `SEX_A`.

- [ ] **Step 1:** Verify every NHIS value code and missing code against `data/raw/nhis/2023/adult-codebook.pdf` (use `pdftotext` and search the variable name). Record, in the JSON, per variable: label, question text, value labels, sentinels, `citation`. Candidate variables, all present in the 2023 header: `DIBEV_A`, `HYPEV_A`, `PHSTAT_A`, `HICOV_A`, `MEDNG12M_A`, `CHDEV_A`, `STREV_A`, `MIEV_A`, `ASEV_A`, `AGEP_A`, `SEX_A`, `WTFA_A`. Map each to the existing construct it measures; any construct NHIS does not measure goes in `known_gaps` with a search as evidence.
- [ ] **Step 2:** Write failing tests: `test_extract_nhis_has_declared_columns`, `test_extract_nhis_missing_column_raises`, `test_nhis_weight_sum_is_plausible` (sum of `WTFA_A` within 0.7x to 1.3x of 258,000,000), `test_every_nhis_edge_has_citation`.
- [ ] **Step 3:** Implement `extract_nhis`, add `build_nhis()` to the script, run `python scripts/build_derived.py --nhis`. Expected: about 29,522 rows.
- [ ] **Step 4:** Add the NHIS rows to `prevalence.py`; run `pytest tests/test_prevalence.py tests/test_mappings.py tests/test_nhis_ingest.py -q`. Expected: pass.
- [ ] **Step 5:** Commit `feat: add NHIS 2023`.

### Task 4: Search over derivation and lineage edges

**Files:**
- Modify: `src/harmonizer/crosswalk.py`
- Test: `tests/test_crosswalk.py`

**Interfaces:**
- Consumes: Tasks 1 and 2.
- Produces: `find_crosswalk(graph, source_uid, target_survey, min_confidence=0.0, max_hops=4, target_wave: int | None = None, max_lineage: int = 4) -> list[CrosswalkPath]`. `target_wave=None` means `BASE_WAVE`, which preserves v2 results. `max_hops` counts alignment and derivation edges; `max_lineage` caps lineage edges separately. `CrosswalkPath.edges` is `tuple[AlignmentEdge | DerivationEdge | LineageEdge, ...]`; new properties `derivation_steps`, `lineage_steps`, `alignment_hops`; `hops` counts alignment and derivation edges only; `is_direct` is true only for exactly two alignment edges and nothing else. Lineage edges are traversed forward always, and backward only when `reversible`.

- [ ] **Step 1:** Write failing tests: `test_derivation_reaches_target_with_no_shared_construct` (variable on `AgeYears`, target variable on `AgeBand5`), `test_derivation_is_not_traversed_backward`, `test_lineage_chain_confidence_is_product`, `test_irreversible_lineage_not_traversed_backward`, `test_reversible_lineage_reaches_earlier_wave`, `test_source_in_earlier_wave_routes_via_lineage_to_2023_then_across`, `test_derivation_cycle_terminates`, `test_lineage_diamond_returns_each_target_once`, `test_unreachable_returns_empty_and_diagnose_explains`, and `test_dijkstra_matches_exhaustive_enumeration_with_derivations_and_lineage` (50 random graphs, every source and target survey, compared with brute-force enumeration of all simple paths using the same edge rules).
- [ ] **Step 2:** Run them; expect FAIL. Run `pytest tests/test_v2_regression.py -q`; expect PASS (it is the guard).
- [ ] **Step 3:** Rework the Dijkstra state to `(uid, alignment_hops, lineage_steps)` and `_neighbours` to yield `(next_uid, edge)` for alignment, derivation, and lineage edges. A path ends at a variable node; the old even-hop filter becomes "node is a variable in the target survey and wave".
- [ ] **Step 4:** Extend `diagnose` to mention lineage and derivation when they were available but unreachable.
- [ ] **Step 5:** Run `pytest -q`. Expected: all pass, including the v2 freeze.
- [ ] **Step 6:** Commit `feat(crosswalk): search across derivations and lineage`.

### Task 5: Loader for waves, lineage, derivations and study metadata

**Files:**
- Modify: `src/harmonizer/mappings.py`
- Create: `src/harmonizer/studies.py`, `metadata/study_metadata.json`, `tests/test_studies.py`
- Test: `tests/test_mappings.py`

**Interfaces:**
- JSON additions: variables take an optional `"wave"` (default 2023) and carry no recode; new top-level `"lineage"`: `{survey, source, source_wave, target, target_wave, confidence, kind, reversible, notes, citation}`; new `"derivations"`: `{source, target, confidence, transform, notes}` where `transform` names an entry in a registry in `recode.py`.
- `studies.py` produces `StudyMeta(survey, wave, sampling_frame, unit_of_analysis, mode, weight_variable, comparability_notes, citation)` and `load_studies(path=DEFAULT_STUDIES) -> dict[tuple[str, int], StudyMeta]`.
- `recode.py` produces `DERIVATIONS: dict[str, Callable[[Any], Any]]` with `"years_to_band5"` (uses the BRFSS five-year band floors already defined in `prevalence.py`; move that constant to `recode.py` and import it back).

- [ ] **Step 1:** Write failing tests: `test_build_graph_loads_lineage_and_derivations`, `test_lineage_naming_undeclared_variable_raises`, `test_every_lineage_edge_has_citation`, `test_unknown_transform_name_raises`, `test_years_to_band5_boundaries` (17 -> `None`, 18 -> 1, 24 -> 1, 25 -> 2, 80 -> 13, `None` -> `None`), `test_study_metadata_loads_and_has_citation`.
- [ ] **Step 2:** Run them; expect FAIL.
- [ ] **Step 3:** Implement. `build_graph` stays backwards compatible when `"lineage"` and `"derivations"` are absent.
- [ ] **Step 4:** Run `pytest -q`. Expected: pass.
- [ ] **Step 5:** Commit `feat(mappings): lineage, derivations, study metadata`.

### Task 6: Age constructs and the first derivation

**Files:**
- Modify: `metadata/schema_mappings.json`, `tests/test_mappings.py`, `tests/test_crosswalk.py`

**Interfaces:**
- Produces: constructs `AgeYears` (continuous) and `AgeBand5` (ordinal, range 1 to 13); alignment edges `PSID:ER35104`, `MEPS:AGE23X`, `NHIS:AGEP_A` -> `AgeYears`, `BRFSS:_AGEG5YR` -> `AgeBand5`; derivation `AgeYears -> AgeBand5` (`years_to_band5`, confidence 1.0).

- [ ] **Step 1:** Write failing test `test_psid_age_reaches_brfss_age_band_only_by_derivation`: the path from `PSID:ER35104` to survey `BRFSS` exists, has `derivation_steps == 1`, and `AgeBand5` is not a construct any PSID variable measures directly (so a shared-construct lookup cannot find it). Add `test_band_to_years_has_no_route`.
- [ ] **Step 2:** Verify `ER35104`, `AGE23X`, `AGEP_A`, `_AGEG5YR` against the codebooks in `data/raw/`; add them with citations.
- [ ] **Step 3:** Run `pytest -q`. Expected: pass; `test_v2_paths_unchanged` still passes.
- [ ] **Step 4:** Commit `feat: age constructs with a directed derivation`.

### Task 7: Lineage data, one survey at a time, and series queries

**Files:**
- Create: `src/harmonizer/series.py`, `tests/test_series.py`, `scripts/find_in_codebook.py`
- Modify: `metadata/schema_mappings.json`, `metadata/study_metadata.json`

**Interfaces:**
- Produces: `SeriesPoint(variable: SurveyVariable, link: LineageEdge | None)`; `Series(survey: str, construct_id: str, points: tuple[SeriesPoint, ...], confidence: float, breaks: tuple[LineageEdge, ...])`; `series_for(graph, construct_id: str, survey: str) -> list[Series]` which starts at each 2023 variable measuring the construct and walks `lineage_to` backward, one `Series` per distinct chain (branches yield several), points ordered by wave; `confidence` is the product of link confidences (1.0 for a one-point series).
- `scripts/find_in_codebook.py <pdf-or-html> <VARNAME>` prints the matching codebook entry, so lineage claims are checked, not recalled.

- [ ] **Step 1:** Write failing tests with a small hand-built graph: `test_series_orders_points_by_wave`, `test_series_confidence_is_product`, `test_series_flags_break`, `test_variable_without_lineage_gives_one_point_series`, `test_missing_wave_gives_shorter_series_not_error`, `test_branching_lineage_gives_multiple_series`.
- [ ] **Step 2:** Run them; expect FAIL. Implement `series_for`; run; expect PASS. Commit `feat(series): multi-year variable series`.
- [ ] **Step 3 (data, per survey):** for MEPS, NHIS, BRFSS and PSID in that order, and only when that survey's documents are in `data/raw/<survey>/<year>/`: for each 2023 variable already in the graph, find its counterpart in each earlier wave using `find_in_codebook.py`, add the variable at that wave (label, question text, value labels, sentinels) and a `lineage` edge with confidence, `kind` (`same`, `rename`, `recode`, `redesign`), `reversible`, and `citation`. Add that survey's `study_metadata.json` rows (sampling frame, unit, mode, weight variable, comparability notes). Where no counterpart exists, add nothing and note it. Confidence guide: identical wording and codes 1.0; rename with identical codes 0.95; categories merged or split 0.6 to 0.8; question reworded 0.5 to 0.7; a documented redesign (NHIS 2019) caps at 0.6.
- [ ] **Step 4:** After each survey: `pytest -q`; commit `data: <survey> lineage 2017-2021`.

### Task 8: Flat baseline, graph-only share, and connected components

**Files:**
- Modify: `src/harmonizer/baseline.py`
- Create: `src/harmonizer/share.py`, `src/harmonizer/islands.py`, `scripts/graph_share.py`, `tests/test_share.py`, `tests/test_islands.py`

**Interfaces:**
- Produces: `FlatConstructIndex.from_graph(graph) -> FlatConstructIndex` with `lookup(source_uid: str, target_survey: str) -> list[str]` (variables in the target survey sharing a construct with the source; one dict hop, no search); `graph_only_share(graph, max_hops=4, max_lineage=4) -> ShareResult` with fields `total: int`, `graph_only: int`, `share: float`, where `total` counts reachable (source variable, target survey) pairs and `graph_only` counts pairs reachable only through a bridge, a derivation step, or a lineage step; `survey_islands(graph, min_confidence: float = 0.0) -> list[frozenset[str]]` using union-find (class `UnionFind` with `find`, `union`).

- [ ] **Step 1:** Write failing tests: `test_flat_lookup_matches_shared_construct`, `test_share_counts_derivation_pair_as_graph_only`, `test_share_zero_when_every_pair_is_direct`, `test_v2_graph_share_is_four_of_seventy_two` (build the v2 subset by passing only wave-2023 variables of PSID, BRFSS, MEPS and no derivations; assert `(4, 72)`), `test_islands_split_when_threshold_rises`, `test_union_find_path_compression_keeps_roots`.
- [ ] **Step 2:** Run them; expect FAIL. Implement; run; expect PASS.
- [ ] **Step 3:** Run `python scripts/graph_share.py` and record the full-graph share in `docs/findings.md`. **Gate:** if tests fail or the share is below 20% and below triple 4/72, stop and submit tag `v2-harmonizer-baseline` with the SPEC edits in Task 10 only.
- [ ] **Step 4:** Commit `feat: flat baseline, graph-only share, islands`.

### Task 9: Interface

**Files:**
- Modify: `app/streamlit_app.py`, `tests/test_app_smoke.py`
- Create: `app/views.py` (extract new view code so the app file does not grow further)

**Interfaces:**
- Consumes: `series_for`, `survey_islands`, `FlatConstructIndex`, `find_crosswalk` with new parameters, `load_studies`.
- Produces: tabs `Crosswalk Finder` (adds wave selector and shows derivation and lineage steps in each route), `Coverage & Blind Spots` (unchanged), `Prevalence Explorer` (now includes NHIS), `Series Over Time` (construct and survey selectors, a table of waves with confidence and break flags, and the study notes for each wave), `Survey Islands` (a threshold slider and the components). The old "alternative design" panel compares against `FlatConstructIndex` as well as the pairwise table.

- [ ] **Step 1:** Write failing tests with Streamlit `AppTest`: `test_series_tab_renders_a_series`, `test_islands_tab_renders`, `test_crosswalk_shows_derivation_step`, `test_app_without_nhis_extract_warns_and_still_runs` (monkeypatch the derived-file path), `test_app_without_psid_extract_still_runs`.
- [ ] **Step 2:** Run; expect FAIL. Implement; run `pytest tests/test_app_smoke.py -v`; expect PASS.
- [ ] **Step 3:** Start the app (`streamlit run app/streamlit_app.py`) and use each tab once, by hand, before moving on.
- [ ] **Step 4:** Commit `feat(app): series and islands views`.

### Task 10: SPEC, README, AI_LOG, clean-clone check

**Files:**
- Modify: `SPEC.md`, `README.md`, `AI_LOG.md`, `pyproject.toml` (version), `docs/benchmark.md` via `scripts/benchmark.py`

- [ ] **Step 1:** Rewrite SPEC section 3 to compare against `FlatConstructIndex` first and the pairwise table second. State that the flat index wins on direct lookups and the graph is needed for derivation, bridge and lineage routes. Put the measured share in the text. Update section 4 invariants (the restated bipartite rule). Section 5 falsification line: the returned path equals the best path found by exhaustive enumeration over all edge types.
- [ ] **Step 2:** Update README: NHIS download and build commands, the new tabs, and the expected test count (read it from `pytest -q`; do not copy the old 175).
- [ ] **Step 3:** Add one `AI_LOG.md` entry per session with what was asked, kept, and changed. Include that the NHIS and lineage data were checked against codebooks.
- [ ] **Step 4:** Run `python scripts/benchmark.py`.
- [ ] **Step 5:** Clone the repo into a new empty folder; follow the README exactly (install, build derived data, `pytest`, start the app). Expected: everything passes and the app starts. Fix the README where it fails.
- [ ] **Step 6:** Commit `docs: spec, readme and log for directed lineage version`.
