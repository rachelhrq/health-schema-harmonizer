# Cross-Survey Health Schema Harmonizer

Find out whether a health question in one national survey has an equivalent in another, how
that question changed from year to year, and whether two answers are safe to compare.
Variables and canonical health concepts form a weighted graph; best-first search finds the
highest-confidence route between surveys, through one-way conversions, and across years, and a
coverage matrix shows where a survey simply does not ask the question.

Surveys: **PSID**, **BRFSS**, **MEPS** and **NHIS**, 2017 to 2023. Respondent microdata is 2023
only (BRFSS 433,323 records, MEPS 18,919 persons, NHIS 29,522 adults); the earlier waves are
codebook metadata. 11 constructs, 164 variable-in-wave nodes, 39 alignment edges, 1 derivation
edge and 115 lineage edges. BRFSS, MEPS and NHIS microdata ship with the repository; PSID's
schema ships, but its microdata requires a free PSID account and cannot be redistributed.

See [SPEC.md](SPEC.md) for the contract, the DS&A argument and the falsification line.

## Install

Python 3.10 or newer.

```bash
git clone https://github.com/rachelhrq/health-schema-harmonizer.git
cd health-schema-harmonizer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Run the tests

The committed BRFSS, MEPS and NHIS extracts in `data/derived/` are all the tests need. No
downloads, no credentials, no network. PSID microdata is not redistributable, so it is not
committed; PSID's mapped variables are still fully usable in the crosswalk finder and the
coverage matrix.

```bash
pytest -q
```

Expect **340 passing and 1 skipped** on a fresh clone (341 with your own PSID extract). The PSID data-contract check is skipped unless you have built
your own PSID extract (see "Rebuild the data from source").

## Start the interface

```bash
streamlit run app/streamlit_app.py
```

Five ways to explore the data, each driven by the graph:

1. **Crosswalk Finder** — search source variables by name, label or question, filter them by
   area (general health, chronic conditions, access to care, spending, demographics) and survey,
   and sort them. A colour-coded ruler explains the minimum confidence. A route diagram and bar
   chart show the best match in each survey, every relevant variable, or one survey, optionally
   across years. Each route gives both question wordings and a downloadable pandas snippet.
2. **Coverage & Blind Spots** — the constructs-by-surveys matrix, colour-coded exact /
   composite / proxy / missing, with the evidence behind each documented gap.
3. **Prevalence Explorer** — pick a construct and filter by age and sex; the app recodes the
   microdata through the graph and compares weighted estimates, with the caveats attached to
   each one.
4. **Series Over Time** — pick a topic and a survey; see the variable in each wave, the
   confidence of every link, breaks flagged below 0.8 with what changed, and the study note for
   each wave.
5. **Survey Islands** — groups of variables connected through shared concepts; raise the
   confidence threshold to see which connections rest on weak links.

In the Crosswalk Finder, tick "Start from an earlier wave" to route from a 2017, 2019 or 2021
variable, and watch for the derivation and lineage steps in each route (for example
`PSID:ER35104`, exact age, reaches `BRFSS:_AGEG5YR`, an age band, through a one-way conversion).

## Rebuild the data from source (optional)

The repository ships the derived extracts, so this is only needed to refresh them.

| Survey | Download | Save to |
|---|---|---|
| BRFSS 2023 | cdc.gov/brfss/annual_data/annual_2023.html, "2023 BRFSS Data (ASCII)" | `data/raw/brfss/2023/brfss_2023_data.asc` |
| MEPS HC-251 | meps.ahrq.gov, HC-251 2023 Full Year Consolidated, xlsx | `data/raw/meps/2023/meps_2023_hc251_data.xlsx` |
| NHIS 2023 | cdc.gov/nchs/nhis, 2023 Sample Adult, CSV | `data/raw/nhis/2023/nhis_2023_adult_data_csv.zip` |
| PSID 2023 | psidonline.isr.umich.edu Data Center; build a cart with the 18 variables in SPEC.md §2.1 | `data/raw/psid/2023/J<jobid>.xlsx` |

Earlier-wave codebooks used for the lineage metadata (BRFSS 2017/2019/2021, MEPS HC-201/216/233,
NHIS 2019/2021, PSID FAM2017ER/FAM2021ER and the Cross-Year Index) are listed in SPEC.md §2.1.
They are documentation, not microdata, and are not needed to run the app or the tests.

```bash
python scripts/build_derived.py --brfss --meps --psid --nhis
python scripts/build_derived.py --summary   # regenerates docs/findings.md
python scripts/benchmark.py                 # regenerates docs/benchmark.md
python scripts/graph_share.py               # how many answers need graph search
```

`build_derived.py` refuses to write the BRFSS extract unless the weights sum to a plausible
US adult population, so a misread column fails loudly instead of silently.

## Layout

```
SPEC.md                      the contract: claims, data, DS&A, falsification line
AI_LOG.md                    build log
metadata/schema_mappings.json  11 constructs, 164 variable-in-wave nodes, 39 + 1 + 115 edges, alignment and lineage cited
metadata/study_metadata.json   frame, unit, mode, weight and notes per survey and wave
data/derived/                committed extracts the tests and app run on
src/harmonizer/
  models.py                  SurveyVariable, HealthConstruct, Alignment/Lineage/DerivationEdge
  graph.py                   SchemaAlignmentGraph, bipartite alignment plus lineage
  crosswalk.py               best-first (Dijkstra) search over all three edge types
  series.py                  a topic across waves, with breaks
  islands.py                 connected components (union-find)
  catalog.py                 group, search and sort the source variables
  confidence.py              named confidence bands
  diagram.py                 route diagrams (Graphviz DOT)
  share.py                   how often an answer needs graph search
  studies.py                 study-level metadata per survey and wave
  recode.py                  sentinel sanitisation and canonical-domain coercion
  mappings.py                load the rules, build the graph
  coverage.py                coverage and blind-spot matrix
  prevalence.py              weighted estimates with caveats
  baseline.py                the flat dictionary and pairwise tables, for comparison
  export.py                  harmonized CSV and pandas snippets
  ingest/                    brfss.py, meps.py, psid.py, nhis.py
app/streamlit_app.py, crosswalk_view.py, views.py
tests/                       341 tests
docs/                        design, plan, benchmark
```

## A note on what "harmonized" means here

The system aligns schemas; it does not make estimates interchangeable. BRFSS and MEPS both
measure cost-barrier-to-care with an exact, high-confidence alignment, and their weighted
estimates still differ by 2.4x because the reference periods differ. Meanwhile the
coronary-heart-disease gap of 1.8x was predicted in advance by a 0.70 confidence weight.
Alignment confidence warns you when a survey measures *less* than a construct; it cannot tell
you two surveys measure the *same* thing. SPEC.md §6 works this through, and
`docs/findings.md` has the full table.
