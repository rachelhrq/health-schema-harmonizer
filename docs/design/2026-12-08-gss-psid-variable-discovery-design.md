# Design: GSS × PSID Variable Discovery & Pooling-Safety Tool

*SI 507 Capstone · Rachel Huang · drafted 2026-12-08 · status: awaiting approval*
*Working name: **CrossWave** (placeholder; rename freely)*

## 1. Intent: why this exists

Researchers who want to study a concept (household income, education, self-rated health)
across the **General Social Survey (GSS)** and the **Panel Study of Income Dynamics (PSID)**,
or across many waves of one of them, spend hours hunting variable names. The ICPSR Metadata
API only describes whole *studies*; existing variable search (ICPSR SSVD, GSS Data Explorer,
PSID Cross-Year Index) matches keywords or lists names, but none of them tells a researcher
**whether two matching variables are actually safe to combine**.

This project builds on Panda & Hemphill (ASIS&T 2026): their work maps variables to shared
concepts by question meaning; their stated limitation is that semantic match alone ignores
study-level methodology. This tool adds that missing layer: concept match **plus**
wave lineage **plus** documented methodological breaks, with evidence for every verdict.

**Core user question:** *"For concept X, which variables measure it in GSS and PSID, which
years can I use, and which years are safe to pool?"*

## 2. Goals, non-goals, anti-goals

**Goals (in scope, target grade A)**
1. Concept search: query → GSS and PSID variables grouped by concept.
2. Wave lineage: every PSID variable chained to its versions across waves (ER numbers);
   every GSS variable mapped to the set of years it was asked.
3. Planning view: coverage timelines for both datasets, the overlap window, and breaks marked.
4. Pooling-safety verdict (`safe` / `caution` / `unsafe` / `unverified`) with the reason and
   a source citation (codebook page, release note).
5. Value-level recode maps for 8–10 hand-verified core concepts (e.g., GSS `degree`
   categories → PSID years of completed education).
6. Export: selected variables + years + ER numbers + recode map as CSV and a pandas snippet.
7. Accuracy evidence: PSID lineage checked against PSID's own Cross-Year Index; reported in SPEC.md.

**Non-goals**
- Analyzing respondent microdata or producing estimates (metadata only).
- Restricted-use data, or datasets beyond GSS and PSID (ANES/NLSY/HRS = future work in SPEC).
- An LLM in the runtime loop (graders must run offline, deterministically).

**Anti-goals (failure even if it "works")**
- A verdict shown without its evidence.
- Reporting `safe` when the tool simply doesn't know; unknown must show as `unverified`.
- Anything that needs U-M credentials or network access to run tests or the app.

## 3. Constraints
- Final due **Dec 13** (accepted to **Dec 20**); check-in due **Dec 8, 11:59 PM**.
- Graders clone and run on their own machines → derived metadata is committed as small JSON;
  raw downloads are fetched by a documented script, never required for `pytest`.
- Required artifacts: SPEC.md, AI_LOG.md, pytest suite, README.md, interface with ≥3 modes.
- Python only; core graph built from scratch (Runestone Vertex/Graph pattern), no networkx in the core.

## 4. Data contract (draft)

| Source | Where from | Fields used | Transform | Assumptions |
|---|---|---|---|---|
| GSS cumulative 1972–2024 (Release 3a), Stata file | gss.norc.org (public) | variable name, variable label, value labels, `YEAR` | per variable, compute set of years with any non-missing response → `years_asked` | GSS mnemonics are stable across years; missing-code conventions per codebook |
| PSID Cross-Year Index (Excel, `psid.xlsx`) | psidonline.isr.umich.edu Data Center (public) | row = one concept-series; columns = ER number per wave; label | each row becomes a lineage chain of Variable nodes linked year→next year | one row = one question series; blank cell = not asked that wave |
| PSID 1968–2023 Individual file labels (`IND2023ER` SAS/Stata definitions) | PSID zip package (already in project docs) | ER name, label | label text for individual-file variables | labels may change wording across waves (e.g., HEAD → REFERENCE PERSON, 2017) |
| Break registry (hand-curated YAML) | GSS 2024 Codebook R3a, GSS "What's New 2024", PSID User Guide | dataset, years, scope, kind, citation | loaded as Break objects attached to waves | every break entry has a citation; registry is incomplete by design (stated in SPEC) |
| Concept vocabulary + recode maps (hand-curated YAML) | built by me, terms aligned to ELSST / ICPSR subject terms | concept id, synonyms, value mappings | concept nodes; MEASURES edges from token match | curated concepts are verified by hand; others are candidates only |

Seed break entries already documented: GSS 2021 primarily web self-administered; GSS 2022/2024
multimode (web + in-person), "Don't Know" display differs by mode, no mode-specific weights;
PSID 2017 terminology change head → reference person.

## 5. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **Typed variable–concept graph + token inverted index** | Most to build; keeps link *types* (lineage vs. cross-dataset vs. break), so it can explain matches and flag unsafe pooling | **Chosen** |
| B | Union-find grouping of linked variables | Fast and simple; loses edge types → cannot explain why or flag breaks | Rejected |
| C | Flat dict + keyword scan / all-pairs label similarity | Simplest; O(N²) pairing, no lineage, misses relabeled waves, blind to breaks | **The baseline A is measured against** |

## 6. DS&A decision

**Structures**
- `Graph` of `Vertex` objects (adjacency dict), node kinds: `Variable`, `Concept`.
  Edge kinds: `MEASURES` (Variable→Concept, weight = match strength),
  `NEXT_WAVE` (Variable→Variable, same series), and breaks stored as `Break` objects on waves.
- `InvertedIndex`: normalized token → set of variable ids (entry point for search).
- `Coverage`: set of years with `__and__` (overlap), `__contains__`, `__len__`;
  `Break`-aware `poolable_segments()`.

**The case where A and C give different answers (video + defense example)**
Search "relation to reference person". Keyword scan over labels finds only 2017+ PSID variables (e.g. ER34703),
because earlier waves say "RELATIONSHIP TO HEAD" (e.g. ER30003, 1968). The graph finds one 2017+ variable, then follows `NEXT_WAVE`
edges backward and returns the full 1968–2023 series. Second case: baseline C reports GSS
2018–2024 as one poolable range; A splits it at the 2021 mode break and marks the verdict
`caution` with the codebook citation.

**Complexity (N variables, L avg tokens/label, k results, W waves in a chain)**

| Operation | A (graph + index) | C (flat scan) |
|---|---|---|
| Build | O(N·L + E) | O(N) |
| Concept search | O(L_q + k) posting-list lookup | O(N·L) scan every query |
| Lineage of one variable | O(W) chain walk | not supported (or O(N) per wave by label guess) |
| Cross-dataset candidates for a concept | O(deg(concept)) 2-hop | O(N²) all-pairs similarity |
| Overlap + break check | O(W + B) | not supported |

Scaling evidence: timing benchmark at N = 1k, 5k, full catalog (~10k+ variables), reported in SPEC.md.

## 7. Falsification line (draft)

"If lineage traversal for any PSID variable returns a set of ER numbers that differs from that
variable's row in PSID's Cross-Year Index, or if the planner reports a year range as `safe` to
pool when it spans a break in the registry, the system does not meet its spec."

## 8. Tests that discriminate (plan)
1. **Lineage vs. ground truth:** for every row of the Cross-Year Index, graph lineage == row.
2. **Label-drift test:** querying the 2017+ wording returns pre-2017 HEAD variables (fails under C).
3. **Break test:** a range spanning GSS 2021 is never `safe`; a broken planner that ignores breaks fails.
4. **Unknown ≠ safe:** a concept pair with no curated evidence returns `unverified`, never `safe`.
5. **Index correctness:** inverted-index search == brute-force label scan on the same tokens.
6. **Graph invariants:** `NEXT_WAVE` edges strictly increase in year; no cycles; MEASURES edges only Variable→Concept.
7. **Recode maps:** every source code maps to exactly one target code or an explicit `missing`.
8. **Scaling:** indexed search faster than flat scan beyond a stated N (benchmark, marked slow).

## 9. Interface (Streamlit; CLI fallback)
1. **Concept search:** type a concept → grouped GSS/PSID variables with years.
2. **Variable detail:** lineage timeline, label changes, breaks, evidence links.
3. **Pooling planner:** pick a GSS and a PSID variable → overlap window, verdict, recode map, export.
4. **Catalog insight page (stretch):** share of keyword matches the graph flags as unsafe to pool.

## 10. Repo layout (proposed)
```
SPEC.md  AI_LOG.md  README.md  requirements.txt
data/raw/        (gitignored; filled by scripts/fetch_data.py)
data/derived/    gss_vars.json, psid_lineage.json (committed)
data/curated/    concepts.yaml, breaks.yaml, recodes.yaml
src/crosswave/   models.py graph.py index.py coverage.py planner.py ingest_gss.py ingest_psid.py
app/streamlit_app.py
tests/
```

## 11. Schedule
- **Dec 8 (tonight):** check-in PDF; repo created; loader prints variable counts.
- **Dec 9–10:** ingest both sources → derived JSON; graph, index, coverage classes + invariant tests.
- **Dec 11–12:** planner + break registry + curated concepts/recodes; discriminating tests; benchmark.
- **Dec 13–15:** Streamlit app, SPEC.md final, README, clean-clone check.
- **By Dec 20:** video (run app → DS&A case → falsification test → one limitation).

## 12. Calls made by Claude (please check)
- Name "CrossWave", repo layout, Streamlit as primary interface.
- Concept vocabulary: small hand-curated list aligned to ELSST/ICPSR terms instead of embeddings
  (keeps runs deterministic; embeddings listed as future work, echoing Panda & Hemphill's mapping step).
- GSS "years asked" derived from non-missing responses in the cumulative file.
- Verdict scale `safe / caution / unsafe / unverified`.
- Target grade: A.

## 13. Left to the builder
Exact tokenizer/stop-words, match-weight formula for `MEASURES`, which 8–10 concepts get recode
maps (start: income, education, age, sex, race/ethnicity, marital status, employment status,
self-rated health, region, household size), Streamlit layout details.
