# AI_LOG

Build log of model assistance. "Kept / changed" records my decisions.

| Date | What I asked | Kept / changed and why |
|---|---|---|
| 2026-12-07/08 | Brainstormed project ideas with Gemini (details from my own notes; not reproduced here) | Kept the ICPSR variable-discovery direction (GSS x PSID); the DS&A choice and scope were settled in the design session below. |
| 2026-12-08 | Claude design session: turn the direction into a design doc (approaches, DS&A decision, falsification line, tests) | Chose approach A (typed graph + inverted index) over union-find and a flat scan. Kept the verdict scale and the "unknown is never safe" rule. Design and plan are in `docs/`. |
| 2026-12-08/09 | Claude builds Tasks 1-2: scaffold, GSS chunked ingest, PSID Cross-Year ingest | Kept; verified real counts (5,877 GSS variables, 12,534 PSID series) for the check-in. Dropped restricted PSID rows. |
| 2026-12-13 | Claude resumes from the plan: Tasks 3-5 (models, graph, index, baseline) | Kept tests as written in the plan. Added an explicit `Break.citation` check and `Coverage.__or__` (needed for lineage coverage). |
| 2026-12-13 | Task 6: curated data + `Catalog` | **Changed the break registry:** the GSS file I have is 1972-2016, not the 2024 release in the plan, so the 2021/2022 mode breaks do not apply. Replaced them with breaks I could verify in the codebook text (1975/1977 sample design, 2002 CAPI, 2004 frame/weights, 2006 Spanish). Tightened concept synonyms and raised the MEASURES threshold to 0.3 after the first run matched thousands of unrelated PSID variables. |
| 2026-12-13 | Task 7: planner | Fixed a bug the plan's test exposed: with no overlap, break checks on non-overlapping ranges produced `caution`; now nothing is pooled so the verdict is `unverified`. |
| 2026-12-13 | Task 8: recode maps + export | **Changed scope:** delivered 4 maps (sex, education, marital, employment) instead of 8-10, because only these have PSID code lists in the codebook I have (family-file codebooks are not in the repo). Lossy steps are documented in `notes`. |
| 2026-12-13 | Task 9: benchmark | Added a pre-tokenized scan column after noticing the first baseline re-tokenized every label per query, which overstated the speedup (2,000x vs the fair 49x). |
| 2026-12-13 | Task 10: Streamlit app | Kept thin (logic in `src/`). Changed result ranking (exact name match first, best concept weight first) after the planner defaults landed on irrelevant variables. |
| 2026-12-13 | Task 11: SPEC, README, clean-clone check | Wrote SPEC limitations from what I observed (exact-year overlap, time-invariant PSID variables), not from the plan. |
