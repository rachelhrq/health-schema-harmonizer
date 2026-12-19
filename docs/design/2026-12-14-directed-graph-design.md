# Directed conversions across surveys

*Design summary · 2026-12-14 · extends `2026-12-13-harmonizer-design.md`*

## What this is

The harmonizer links survey variables to shared health concepts and finds the best route
between surveys. This change makes those routes richer: some conversions only work in one
direction, and each loses some information. A researcher can then ask not just "is there an
equivalent variable?" but "what is the least lossy way to get this variable into that form?"

## Why

Today most cross-survey questions are answered by a simple concept-to-variables lookup, so the
graph search contributes in only a few cases. Directed conversions give the search real work
and make the result usable: a route produces a harmonized column, not just an explanation.

## What changes

- **Directed conversion edges** between concepts. A conversion carries a transform and a
  confidence for how much information survives. Coarsening is allowed (exact age to an age band,
  a 5-point scale to a 3-point scale); the reverse is not.
- **NHIS** joins PSID, BRFSS and MEPS, giving more partial overlaps and more routes that pass
  through a third survey.
- **Multi-year lineage** across 2017, 2019, 2021 and 2023. A variable links to its successor in
  the next wave, with a confidence for how much changed, so a topic becomes a continuous series
  with breaks flagged (for example, NHIS's 2019 redesign). Routes can cross surveys and years in
  one query. This uses study-level and variable-level metadata from each year's codebook;
  respondent microdata stays at 2023.
- **Search** extends to follow directed conversions. The existing exhaustive-search test is
  extended to cover them.
- **A measured share** of how many results need graph search rather than a plain lookup,
  reported before and after.

## What stays the same

Across surveys, variables connect only through shared concepts. The one exception is a
variable's successor in the next year of the same survey. Existing routes and the
current interface keep working. No survey-weight calibration across sampling frames.

## Not included

- Turning measured values (blood pressure, lab results) into diagnoses; that needs clinical
  cutoffs and is a separate question.
- An LLM or external graph database. The search stays self-contained and testable offline.
- Public hosting. The app includes restricted PSID data and stays private.
- Respondent microdata for 2017-2021, and so a prevalence-over-time view (possible later).

## Later layers

Keyword search over concept names and question wording, an evaluation set of researcher
queries, an interactive graph view, and a landing page that explains the method in plain
language. The idea of pairing a graph with a conversational front end comes from DataChat
(Fan et al., arXiv 2305.18358); here the front end would be a deterministic index.
