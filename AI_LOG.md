# AI build log

Models used: Google Gemini (early ideation), Claude Opus 5.5 and Claude Opus 5 (design,
implementation, review) through Claude Code with access to this repository and the raw data
files. One entry per working session.

---

### 2026-10 — Gemini, project ideation

**Asked:** which of several project ideas best fit the SI 507 rubric; later, to draft
pre-proposal write-ups and a Milestone 1 proposal around research-data-management topics.

**Kept:** the framing of metadata-driven data linkage and harmonization as the domain, and
the instinct that a graph structure was the right DS&A choice.
**Changed:** everything downstream. The candidate ideas were reshaped repeatedly, and the
final project came from a later draft spec I wrote myself.

---

### 2026-12-08 — Claude Opus 5.5, first project (var-wayfinder)

**Asked:** to help scope and build a GSS/PSID variable-discovery tool, then to write the
design, plan and implementation.

**Kept:** the completed tool, tagged `v1-var-wayfinder`. It passes 56 tests.
**Changed:** I abandoned it as the submission. Working on it taught me the shape of the
problem, and the health-harmonizer spec I then drafted was a better fit for the rubric: a
real algorithm rather than a lineage walk, three surveys rather than two, and microdata
rather than metadata alone.
**Worth recording:** Claude found a bug in my GSS ingest that I would not have caught. The
ICPSR cumulative file stores "not asked" as a labelled code (`0 = IAP`) rather than as
missing, so every variable looked as though it had been asked in all 31 years. The fix is
pinned by a test.

---

### 2026-12-13 — Claude Opus 5, pivot and verification

**Asked:** to start over from a SPEC draft I had written with another LLM for a
three-survey health schema harmonizer, keeping both its structure and its content.

**Kept:** the whole design — bipartite graph, modified Dijkstra over multiplicative
confidence, the nine constructs, the class invariants, the three-clause falsification line,
and the complexity table. That is my spec and it survived contact with the data.

**Changed, and why:** I asked Claude to verify the spec before building, and the PSID
variable codes in it were fabricated by the drafting model. `ER81775` is "TOTAL FAMILY
INCOME-2020", `ER81915` is "TOTAL CONSUMPTION", `ER81770` is an accuracy flag for social
security income. None are health variables. Claude searched the PSID Cross-Year Index and the
`IND2023ER.do` label file and produced the real 2023 codes (`ER84520` general health status,
`ER84587` diabetes, and so on), which I then re-requested from the Data Center.

Three further corrections came out of that check, and each improved the project rather than
patching it:
- PSID has **no** cost-barrier-to-care item at all. Instead of dropping the construct, it
  became the documented blind spot that justifies multi-hop search.
- PSID measures insurance at the family level while BRFSS and MEPS measure it per person.
  That is now a flagged unit mismatch instead of a silent error.
- Sentinel codes had to move from per-survey to per-variable, because BRFSS `9` is "refused"
  for `DIABETE4` but a real 60–64 age band for `_AGEG5YR`.

---

### 2026-12-13 — Claude Opus 5, implementation

**Asked:** to implement the corrected design test-first, task by task.

**Kept:** the module layout and nearly all generated code. Each task was written as failing
tests first, and the tests caught two real defects during the build:
- the ordinal recode let an out-of-range value through, which I fixed structurally by
  wrapping every recode in `domain_guarded` so the `AlignmentEdge` invariant holds by
  construction rather than by convention;
- the data-contract test flagged quantitative variables whose observed values are not an
  exhaustive code list, which needed an explicit `quantitative` marker.

**Changed:** I rejected the first `find_crosswalk` signature, which returned a result object
carrying both paths and a reason; the falsification line is stated over the returned paths,
so the function returns a ranked list and `diagnose()` explains an empty one separately.

**Verified rather than trusted:** BRFSS column positions were checked against the real
874 MB file before use, and the build script now aborts unless the weights sum to within
30% of the US adult population (measured 0.99x). Every MEPS variable label was confirmed
against the official HC-251 codebook PDF.

**My own analysis:** the 2.4x BRFSS/MEPS divergence on cost-barrier-to-care is the finding I
care about, and reading the two question texts side by side is what identified the reference
period, not the coding, as its cause. That reading is mine; SPEC.md §6 is where it is argued.
