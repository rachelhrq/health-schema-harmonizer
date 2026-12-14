# CrossWave (var-wayfinder)

Finds GSS and PSID variables for a concept, traces each through its survey waves, and gives an
evidence-backed verdict on which years are safe to pool. See `SPEC.md` for the contract and `AI_LOG.md`
for how models were used.

## Install
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
Python 3.10+.

## Run tests (offline; uses committed `data/derived/`)
```
pytest                 # everything, ~20 s
pytest -m "not slow"   # skip the scaling benchmark test
```

## Run the app
```
streamlit run app/streamlit_app.py
```
Pages: Concept search, Variable detail, Pooling planner (CSV + pandas snippet export), Insight.

## Rebuild the derived data (optional)
Raw files are not committed. Put the GSS 1972-2016 cumulative Stata file (ICPSR 36797) in
`data/raw/gss/`, and the PSID Cross-Year Index Excel as `data/raw/psid/psid.xlsx` plus `IND2023ER.do`
from the 1968-2023 Individual file package in `data/raw/psid/`. Then:
```
python scripts/build_derived.py --gss --psid
python scripts/benchmark.py        # rewrites docs/benchmark.md
```
