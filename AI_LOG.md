# AI Build Log
One entry per session using an LLM: date, prompt intent, what was kept, and what changed (with rationale).

### 2026-10 — Gemini Hydrogen
- **Asked:** Compare SI 507 project candidates for researcher value; draft pre-proposal notes and a Milestone 1 proposal on research-data management.
- **Kept:** Metadata-driven data linkage/harmonization framing and the instinct to model relationships as a graph.
- **Changed:** Everything downstream—ideas were reworked repeatedly and replaced by a later spec.

### 2026-12-08 — LLM coding assistant - Claude Sonnet 5.5
- **Asked:** Scope, design, plan, and implement `var-wayfinder`, a GSS/PSID variable-discovery tool.
- **Kept:** Nothing as the final submission.
- **Changed:** Abandoned in favor of a three-survey microdata harmonizer so the rubric relies on multi-hop search and microdata rather than two-survey metadata lineage.

### 2026-12-13 — LLM coding assistant (verification and pivot) - Claude Sonnet 5.5
- **Asked:** Rebuild from a three-survey health schema-harmonization spec draft while preserving its structure and content.
- **Kept:** Bipartite graph, modified Dijkstra over multiplicative confidence, nine constructs, invariants, three-clause falsification rule, and complexity table.
- **Changed:** Replaced fabricated PSID codes (`ER81775`, `ER81915`, `ER81770`) with verified 2023 codes (`ER84520`, `ER84587`, etc.) from the Cross-Year Index and `IND2023ER.do` before re-requesting data; modeled PSID's missing cost-barrier item as a blind spot; flagged household-vs-person insurance units; moved sentinels from per-survey to per-variable (e.g., BRFSS `9` in `DIABETE4` vs. `_AGEG5YR`).

### 2026-12-13 — LLM coding assistant (implementation) - Claude Sonnet 5.5
- **Asked:** Implement the verified design test-first, task by task.
- **Kept:** Module layout and generated code.
- **Changed:** Split `diagnose()` from `find_crosswalk` so empty results are explained separately from ranked paths; wrapped recodes in `domain_guarded` to enforce `AlignmentEdge` invariants; added a `quantitative` marker for non-exhaustive code lists; added BRFSS 874 MB offset checks, a US-adult weight gate (`0.99x`, +/-30% abort), and HC-251 label verification; authored the `SPEC.md` §6 analysis attributing the `2.4x` BRFSS/MEPS divergence to reference periods rather than recoding.

### 2026-12-14 — LLM coding assistant - Claude Sonnet 5.5
- **Asked:** Audit graph-search necessity, then add NHIS, directed construct edges, and 2017–2023 lineage test-first.
- **Kept:** Necessity audit (`4/72` queries needed graph search over a flat lookup) and v2 tagged as `v2-harmonizer-baseline`.
- **Changed:** Rewrote Section 3; dropped NHANES and clinical-threshold derivations as out of scope; rejected an offline-untestable DataChat-style LLM front end (arXiv 2305.18358); verified NHIS codes with `scripts/find_in_codebook.py`, HC titles, Cross-Year Index lineage, and survey break citations (MEPS 2018, PSID 2021) instead of trusting memory or subagent URLs; reported both `75.7%` (vs. construct map) and `9.0%` / `52/575` (vs. lineage-aware lookup) in `SPEC` §3.3.

### 2026-12-19 — LLM coding assistant - Claude Sonnet 5.5
- **Asked:** Review the folder and plans, then upgrade Crosswalk Finder with better search/sort/grouping, a minimum-confidence ruler, route/confidence visuals, multi-survey results, and CSV export.
- **Kept:** Mapping-file area grouping, text search, area/survey filters, four sort orders, confidence ruler (extended to Survey Islands), route diagrams, confidence bar chart, CSV download, and `321 -> 341` passing tests.
- **Changed:** Replaced the single target-survey box with a "Show" menu (best match per survey, all relevant variables, or one survey with optional prior years); fixed an invisible `0.00` ruler marker and mid-word label clipping found via app screenshots; flagged that the four confidence-band names and cutoffs came from the assistant rather than the spec (except the `0.80` break line).