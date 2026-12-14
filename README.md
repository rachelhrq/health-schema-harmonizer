# Cross-Survey Health Schema Harmonizer

Find out whether a health question in one national survey has an equivalent in another, and
whether the two are safe to compare. Variables and canonical health concepts form a weighted
bipartite graph; best-first search finds the highest-confidence route between surveys, and a
coverage matrix shows where a survey simply does not ask the question.

Surveys: **PSID 2023**, **BRFSS 2023 LLCP** (433,323 records), **MEPS HC-251 2023**
(18,919 persons). Nine canonical constructs, 39 variables, 27 alignment edges. BRFSS and
MEPS microdata ship with the repository; PSID's schema ships, but its microdata requires a
free PSID account and cannot be redistributed.

See [SPEC.md](SPEC.md) for the contract, the DS&A argument and the falsification line.

## Install

Python 3.10 or newer.

```bash
git clone <this repository>
cd Project_Final
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Run the tests

The committed BRFSS and MEPS extracts in `data/derived/` are all the tests need. No
downloads, no credentials, no network. PSID microdata is not redistributable, so it is not
committed; PSID's 39 mapped variables are still fully usable in the crosswalk finder and the
coverage matrix.

```bash
pytest -q
```

Expect **175 passing**. The PSID data-contract check is skipped unless you have built
your own PSID extract (see "Rebuild the data from source").

## Start the interface

```bash
streamlit run app/streamlit_app.py
```

Three ways to explore the data, each driven by the alignment graph:

1. **Crosswalk Finder** — pick a variable and a target survey; see ranked routes with
   confidence, both question wordings, and a downloadable pandas recoding snippet. Drop the
   confidence slider or allow a bridge to watch proxy routes appear and disappear.
2. **Coverage & Blind Spots** — the constructs-by-surveys matrix, colour-coded exact /
   composite / proxy / missing, with the evidence behind each documented gap.
3. **Prevalence Explorer** — pick a construct and filter by age and sex; the app recodes the
   microdata through the graph and compares weighted estimates, with the caveats attached to
   each one.

## Rebuild the data from source (optional)

The repository ships the derived extracts, so this is only needed to refresh them.

| Survey | Download | Save to |
|---|---|---|
| BRFSS 2023 | cdc.gov/brfss/annual_data/annual_2023.html, "2023 BRFSS Data (ASCII)" | `data/raw/LLCP2023.ASC` |
| MEPS HC-251 | meps.ahrq.gov, HC-251 2023 Full Year Consolidated, xlsx | `data/raw/h251.xlsx` |
| PSID 2023 | psidonline.isr.umich.edu Data Center; build a cart with the 18 variables in SPEC.md §2.1 | `data/raw/J<jobid>.xlsx` |

```bash
python scripts/build_derived.py --brfss --meps --psid
python scripts/build_derived.py --summary   # regenerates docs/findings.md
python scripts/benchmark.py                 # regenerates docs/benchmark.md
```

`build_derived.py` refuses to write the BRFSS extract unless the weights sum to a plausible
US adult population, so a misread column fails loudly instead of silently.

## Layout

```
SPEC.md                      the contract: claims, data, DS&A, falsification line
AI_LOG.md                    build log
metadata/schema_mappings.json  9 constructs, 39 variables, 27 edges, every edge cited
data/derived/                committed extracts the tests and app run on
src/harmonizer/
  models.py                  SurveyVariable, HealthConstruct, AlignmentEdge, invariants
  graph.py                   SchemaAlignmentGraph, strict bipartiteness
  crosswalk.py               best-first (Dijkstra) path search
  recode.py                  sentinel sanitisation and canonical-domain coercion
  mappings.py                load the rules, build the graph
  coverage.py                coverage and blind-spot matrix
  prevalence.py              weighted estimates with caveats
  baseline.py                the pairwise-dictionary alternative, for comparison
  export.py                  harmonized CSV and pandas snippets
  ingest/                    brfss.py, meps.py, psid.py
app/streamlit_app.py
tests/                       175 tests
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
