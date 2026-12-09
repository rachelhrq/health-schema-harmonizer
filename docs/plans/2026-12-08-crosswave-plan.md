# CrossWave Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Streamlit tool that finds GSS and PSID variables for a concept, traces each through its waves, and gives an evidence-backed pooling-safety verdict.

**Architecture:** Raw public files → ingest scripts → small committed derived JSON. A from-scratch typed graph (Variable/Concept vertices; MEASURES and NEXT_WAVE edges) plus a token inverted index answer search; a planner intersects year coverage and checks a hand-curated break registry. A flat keyword scan (`baseline.py`) is the comparison alternative.

**Tech Stack:** Python 3.10, pandas (+openpyxl), PyYAML, pytest, Streamlit. No networkx in `src/`.

**Spec:** `docs/design/2026-12-08-gss-psid-variable-discovery-design.md`

## Global Constraints
- Python 3.10 (user's machine has 3.10.12); deps pinned in `requirements.txt`: pandas, openpyxl, pyyaml, pytest, streamlit.
- `pytest` must pass offline from a clean clone using only committed files (`data/derived/`, `data/curated/`, `tests/fixtures/`).
- Raw downloads live in `data/raw/` (gitignored); no credentials or network at test/app time.
- Variable ids: `"GSS:<mnemonic>"` lowercase (e.g. `GSS:educ`), `"PSID:<ER name>"` uppercase (e.g. `PSID:ER30003`).
- Verdict values exactly: `safe`, `unverified`, `caution`, `unsafe`; severity order in that sequence; unknown is never `safe`.
- Every Break and every RecodeMap carries a non-empty `citation`.
- Every class docstring states its invariants (rubric 2.2).
- Machine note: the connected folder blocks file deletion by default; before the first `git commit`, request delete permission for `Project_Final` (git removes its own lock files).

## Review Focus
1. Query with no matching tokens / only stopwords → empty result, no exception (Task 5 test `test_search_empty_and_stopword_queries`).
2. GSS variable asked in zero years (all missing) → excluded from catalog, not shown with empty coverage (Task 1 test `test_never_asked_variable_dropped`).
3. PSID crosswalk row with gaps (variable skipped some waves) → lineage keeps only asked waves in year order, no None nodes (Task 2 test `test_lineage_row_with_gaps`).
4. Planner given two variables with no overlapping years → overlap empty, verdict `unverified` with reason "no overlapping years", never `safe` (Task 7 test `test_no_overlap_is_unverified`).
5. Mixed-case / punctuated queries ("Relation-to Reference PERSON") match the same as clean lowercase (Task 5 test `test_tokenize_normalizes_case_and_punctuation`).

---

### Task 1: Repo scaffold, GSS ingest, and count CLI  ← **tonight's check-in deliverable**

**Files:**
- Create: `README.md` (install / get data / test / run sections), `requirements.txt`, `.gitignore` (`data/raw/`, `__pycache__/`, `.venv/`), `src/crosswave/__init__.py`, `src/crosswave/ingest_gss.py`, `scripts/build_derived.py`, `pyproject.toml` (package `crosswave` under `src/`, pytest `pythonpath = ["src"]`)
- Test: `tests/test_ingest_gss.py`, `tests/fixtures/mini_gss.dta` (written by the test from a tiny DataFrame via `DataFrame.to_stata` with variable labels)

**User action first:** download the GSS 1972–2024 cumulative Stata file (Release 3a) from gss.norc.org → unzip into `data/raw/gss/`.

**Interfaces:**
- Produces: `extract_gss_metadata(dta_path: Path, chunksize: int = 5000) -> list[dict]`; each dict `{"name": str, "label": str, "years": list[int], "value_labels": dict[str, str]}`; years sorted ascending; variables with no years omitted; `year`/`id` design columns kept.
- Produces: `data/derived/gss_vars.json` (list of those dicts).
- Produces CLI: `python scripts/build_derived.py --gss` prints `GSS: <n> variables, <y> survey years (<min>–<max>)`.

- [ ] **Step 1: Write failing tests** `test_years_from_nonmissing` (fixture: var `educ` non-missing in 1972 and 2021 only → `years == [1972, 2021]`), `test_label_and_value_labels_carried` (label "highest year of school completed"), `test_never_asked_variable_dropped` (all-NaN column absent from output).
- [ ] **Step 2:** `pytest tests/test_ingest_gss.py -v` → FAIL (module not found).
- [ ] **Step 3: Implement `extract_gss_metadata`.** Use `pandas.read_stata(path, iterator=True, chunksize=chunksize, convert_categoricals=False)`; labels from `reader.variable_labels()` / `reader.value_labels()`; per chunk `df.notna().groupby(df["year"]).any()` and OR into a running result (never load all ~7k columns × 75k rows at once). Write `build_derived.py` with `--gss` / `--psid` flags.
- [ ] **Step 4:** tests PASS; then run on real data: `python scripts/build_derived.py --gss` → prints counts. **Screenshot this for the check-in.**
- [ ] **Step 5: Commit** (`git init` first; request delete permission per Global Constraints) `feat: scaffold repo and GSS metadata ingest`.

### Task 2: PSID ingest (cross-year index + individual-file labels)

**Files:** Create `src/crosswave/ingest_psid.py`; Modify `scripts/build_derived.py`; Test `tests/test_ingest_psid.py`, `tests/fixtures/mini_xyr.xlsx`, `tests/fixtures/mini_ind.do`.

**User action first:** download PSID Cross-Year Index Excel (Data Center → Cross-Year Index → "Excel version") into `data/raw/psid/psid.xlsx`, and the 1968–2023 Individual file package; put `IND2023ER.do` in `data/raw/psid/`.

**Interfaces:**
- Produces: `parse_label_file(do_path: Path) -> dict[str, str]` (ER name → label) from Stata `label variable ER30003 "…"` lines.
- Produces: `parse_crosswalk(xlsx_path: Path, labels: dict[str, str]) -> list[dict]`; each `{"series_id": str, "label": str, "waves": list[{"year": int, "name": str, "label": str}]}`, waves sorted by year, blank cells skipped; `series_id` = first-wave name.
- Produces: `data/derived/psid_lineage.json`; CLI `--psid` prints `PSID: <s> series, <v> wave-variables`.

- [ ] **Step 1: Inspect** `psid.xlsx` with `pd.read_excel(..., nrows=5)`; record the actual column names in the module docstring (year columns, label column, file-type column). Build `mini_xyr.xlsx` with the same columns: one row `ER30003`(1968) … `ER34703`(2019) for relationship-to-head/reference-person, one row with a gap.
- [ ] **Step 2: Failing tests** `test_parse_label_file` (`ER30003 → "RELATIONSHIP TO HEAD 68"`), `test_lineage_row_order` (years strictly increasing), `test_lineage_row_with_gaps`, `test_per_wave_labels_attached` (2019 wave label contains "REFERENCE PERSON", 1968 contains "HEAD").
- [ ] **Step 3:** run → FAIL. **Step 4:** implement both functions. **Step 5:** PASS; run `--psid` on real data. **Step 6: Commit** `feat: PSID cross-year lineage ingest`.

### Task 3: Domain models

**Files:** Create `src/crosswave/models.py`; Test `tests/test_models.py`.

**Interfaces (Produces):**
- `Coverage(years: Iterable[int])` — invariant: stores a frozenset of ints; `__and__ -> Coverage`, `__contains__(int)`, `__len__`, `__iter__` (ascending), `__bool__`, `__eq__`, `__repr__ "Coverage(1972..2024, n=34)"`; `span() -> tuple[int, int] | None`; `split_at(break_years: Iterable[int]) -> list[Coverage]` (a break at Y starts a new segment at the first year ≥ Y).
- `@dataclass(frozen=True) Variable(var_id: str, dataset: str, name: str, label: str, coverage: Coverage, series_id: str | None = None)` — invariant: `var_id == f"{dataset}:{name}"`; dataset ∈ {"GSS","PSID"}; hash/eq by `var_id`.
- `@dataclass(frozen=True) Concept(concept_id: str, label: str, synonyms: tuple[str, ...])`.
- `@dataclass(frozen=True) Break(dataset: str, year: int, kind: str, severity: str, description: str, citation: str, applies_to: tuple[str, ...] = ())` — severity ∈ {"caution","unsafe"}; empty `applies_to` = whole dataset; `affects(cov: Coverage) -> bool` true iff `min < year <= max` of cov.
- `VERDICT_ORDER = ("safe", "unverified", "caution", "unsafe")`; `worst(*verdicts: str) -> str`.

- [ ] **Step 1: Failing tests** `test_coverage_overlap` (`Coverage([2016,2018,2021]) & Coverage([2017,2019,2021]) == Coverage([2021])`), `test_split_at_break` (`Coverage([2016,2018,2021,2022]).split_at([2021])` → `[{2016,2018},{2021,2022}]`), `test_break_affects_only_spanning_ranges` (2021 break: affects {2018,2021}, not {2021,2022}, not {2016,2018}), `test_variable_id_invariant` (mismatched id raises ValueError), `test_worst_verdict` (`worst("safe","caution") == "caution"`, `worst("safe","unverified") == "unverified"`), `test_bad_severity_rejected`.
- [ ] **Step 2:** FAIL. **Step 3:** implement (validate in `__post_init__`). **Step 4:** PASS. **Step 5: Commit** `feat: domain models`.

### Task 4: Typed graph (from scratch, Runestone pattern)

**Files:** Create `src/crosswave/graph.py`; Test `tests/test_graph.py`.

**Interfaces:**
- Consumes: `Variable`, `Concept` (Task 3).
- Produces: `Vertex(key: str, kind: str, payload)`; `Graph` with `add_vertex(key, kind, payload) -> Vertex`, `add_edge(src: str, dst: str, kind: str, weight: float = 1.0) -> None`, `neighbors(key, kind=None) -> list[tuple[Vertex, dict]]`, `predecessors(key, kind=None)`, `lineage(var_key: str) -> list[Variable]` (walks NEXT_WAVE backward to root, then forward; ascending year), `concept_members(concept_key, min_weight=0.0) -> list[Variable]`, `__len__`, `__contains__`, `__getitem__`, `__iter__`.
- Edge kinds: `"MEASURES"` (Variable→Concept only), `"NEXT_WAVE"` (Variable→Variable, same dataset, same series, src max year < dst min year). Violations raise `ValueError`. Keep reverse adjacency for `predecessors`.

- [ ] **Step 1: Failing tests** `test_lineage_from_middle_returns_full_chain` (3-wave chain, start at middle → all 3 ascending), `test_next_wave_must_increase_year`, `test_next_wave_rejects_cross_dataset`, `test_measures_only_variable_to_concept`, `test_concept_members_respects_min_weight`, `test_no_cycles_possible` (year-increase rule makes cycle insertion raise).
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS. **Step 5: Commit** `feat: typed lineage/concept graph`.

### Task 5: Inverted index + flat-scan baseline

**Files:** Create `src/crosswave/index.py`, `src/crosswave/baseline.py`; Test `tests/test_index.py`.

**Interfaces (Produces):** `tokenize(text: str) -> list[str]` (lowercase, split on non-alphanumerics, drop stopwords {"the","of","a","an","to","in","for","and","or"} and 2-digit year suffixes like "68"); `InvertedIndex.add(var_id: str, text: str)`, `InvertedIndex.search(query: str) -> set[str]` (AND across tokens; empty set for no tokens); `flat_search(variables: Iterable[Variable], query: str) -> set[str]` (same tokenizer, linear scan).

- [ ] **Step 1: Failing tests** `test_index_matches_flat_scan` (on fixture catalog, 10 queries, equal sets), `test_tokenize_normalizes_case_and_punctuation`, `test_search_empty_and_stopword_queries`, `test_and_semantics`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: inverted index and baseline scan`.

### Task 6: Curated data + Catalog (search that follows the graph)

**Files:** Create `data/curated/concepts.yaml`, `data/curated/breaks.yaml`, `src/crosswave/catalog.py`; Test `tests/test_catalog.py`, `tests/fixtures/derived/` (mini gss_vars.json + psid_lineage.json).

**Seed `breaks.yaml` (exact):**
- GSS 2021, kind `mode`, severity `caution`, "Fielded primarily as web self-administered questionnaire; Don't Know display changed for opinion items", citation "GSS 2024 Codebook R3a, pp. 7–9".
- GSS 2022, kind `mode`, severity `caution`, "Multimode web + in-person; current weights do not support single-mode analysis", citation "GSS 2024 Codebook R3a, pp. 8–9".
- PSID 2017, kind `terminology`, severity `caution`, "'Head' renamed 'Reference Person'", citation "PSID Main Interview User Manual, 2017" (verify page while curating).

**`concepts.yaml`:** 10 concepts (income, education, age, sex, race_ethnicity, marital_status, employment_status, self_rated_health, region, household_size, relationship_to_reference_person) each with synonym phrases including both eras' wording.

**Interfaces:**
- Consumes: Tasks 1–5.
- Produces: `Catalog.load(derived_dir: Path, curated_dir: Path) -> Catalog` with `.graph`, `.index`, `.breaks: list[Break]`, `.concepts`; `Catalog.search(query: str) -> list[SearchHit]`, `SearchHit(variable: Variable, via: str)` with `via ∈ {"direct","lineage","concept"}`; direct hits expanded through `graph.lineage`, then through concepts the hits MEASURE; deduped, direct first. MEASURES rule: synonym tokens ⊆ label tokens; weight = |synonym tokens| / |label tokens|.

- [ ] **Step 1: Failing tests** `test_label_drift_recovered_by_lineage` — `search("relation reference person")` returns the 1968 `ER30003` ("RELATIONSHIP TO HEAD 68") with `via="lineage"` **and** `flat_search` on the same catalog does not (this is the DS&A discriminating test); `test_concept_bridges_datasets` (a GSS and a PSID variable both returned for "highest grade education"); `test_breaks_loaded_with_citations`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: catalog search over graph`.

### Task 7: Pooling planner

**Files:** Create `src/crosswave/planner.py`, `data/curated/recodes.yaml` (empty list for now); Test `tests/test_planner.py`.

**Interfaces:**
- Consumes: `Catalog`, `Coverage`, `Break`, `worst`.
- Produces: `PoolingPlan` dataclass `(variables: list[Variable], coverages: dict[str, Coverage], overlap: Coverage, segments: dict[str, list[Coverage]], breaks: list[Break], verdict: str, reasons: list[str], citations: list[str])`; `plan(catalog: Catalog, var_ids: list[str]) -> PoolingPlan`; `assess_range(catalog, var_id: str, years: Coverage) -> tuple[str, list[Break]]`.
- Rules: per variable, coverage = union of lineage coverages; break verdict = worst severity of breaks that `affects` it (dataset match, `applies_to` empty or contains name); cross-dataset pair verdict = `safe` only if a recode entry links both series, else `unverified` with reason "no curated equivalence"; empty overlap → `unverified`, reason "no overlapping years"; final = `worst(...)`.

- [ ] **Step 1: Failing tests** `test_range_spanning_break_never_safe` (**falsification test**: every pair of GSS years straddling a registry break gives verdict ≠ "safe"), `test_lineage_matches_crosswalk` (**falsification test**, runs on `data/derived/psid_lineage.json`: for every series, `[v.name for v in graph.lineage(first)] == crosswalk names`), `test_no_overlap_is_unverified`, `test_unknown_pair_is_unverified`, `test_segments_split_at_breaks`, `test_reasons_carry_citations`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: pooling planner and falsification tests`.

### Task 8: Recode maps + export

**Files:** Modify `data/curated/recodes.yaml` (8–10 hand-verified maps, each with citation to codebook entries); Create `src/crosswave/recodes.py`, `src/crosswave/export.py`; Test `tests/test_recodes.py`.

**Interfaces:** `RecodeMap(concept_id, source_var: str, target_var: str, mapping: dict[str, str], citation: str)` — invariant: every source code in the variable's value labels maps to exactly one target code or `"missing"`; `load_recodes(path) -> list[RecodeMap]`; `to_csv(plan: PoolingPlan, path: Path) -> None` (columns: dataset, var_id, year, name, label, verdict); `pandas_snippet(plan: PoolingPlan) -> str` (valid Python: `compile(snippet, "x", "exec")` succeeds).

- [ ] **Step 1: Failing tests** `test_every_source_code_mapped`, `test_curated_pair_becomes_safe_when_no_breaks`, `test_export_csv_one_row_per_variable_year`, `test_snippet_compiles`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: recode maps and export`.

### Task 9: Scaling benchmark

**Files:** Create `scripts/benchmark.py`; Test `tests/test_scaling.py` (marked `@pytest.mark.slow`, registered in `pyproject.toml`).

- [ ] **Step 1:** `test_index_faster_than_scan_at_scale`: on the full derived catalog, 50 queries, indexed total time < flat-scan total time / 5.
- [ ] **Step 2:** `benchmark.py` times index vs scan and lineage vs label-guess at N = 1k, 5k, full; writes `docs/benchmark.md` table for SPEC.md.
- [ ] **Step 3:** run both; **Step 4: Commit** `test: scaling benchmark`.

### Task 10: Streamlit app

**Files:** Create `app/streamlit_app.py` (thin; all logic stays in `src/`); Test `tests/test_app_smoke.py` using `streamlit.testing.v1.AppTest` (app runs without exception, each page renders).

Pages: **Concept search** (query → table grouped by dataset, `via` column); **Variable detail** (lineage table + year timeline, breaks with citations); **Pooling planner** (pick one GSS + one PSID variable → overlap, segments, verdict badge, reasons, recode map, CSV download + snippet); **Insight** (stretch: share of concept matches that are not `safe`).

- [ ] Steps: failing smoke test → build pages → PASS → `streamlit run app/streamlit_app.py` manual check → commit `feat: streamlit interface`.

### Task 11: SPEC.md, AI_LOG.md, README, clean-clone check

**Files:** Create `SPEC.md` (four required sections, from the design doc + `docs/benchmark.md` numbers + "Guarantees / does not guarantee"), `AI_LOG.md` (entries from Dec 8 on: brainstorm with Gemini, this design session, each build session — date, ask, kept/changed/why); finalize `README.md`.

- [ ] Step 1: write docs. Step 2: `git clone <repo> /tmp/cc && cd /tmp/cc && pip install -r requirements.txt && pytest && streamlit run app/streamlit_app.py` → all pass/start. Step 3: read SPEC.md beside code; fix any mismatch. Step 4: commit `docs: SPEC, AI_LOG, README`.
