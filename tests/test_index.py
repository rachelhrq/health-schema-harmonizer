from crosswave.baseline import flat_search
from crosswave.index import InvertedIndex, tokenize
from crosswave.models import Coverage, Variable

LABELS = [
    ("PSID", "ER30003", "RELATIONSHIP TO HEAD 68"),
    ("PSID", "ER34503", "RELATION TO REFERENCE PERSON 17"),
    ("GSS", "educ", "HIGHEST YEAR OF SCHOOL COMPLETED"),
    ("GSS", "degree", "RS HIGHEST DEGREE"),
    ("GSS", "health", "CONDITION OF HEALTH"),
    ("PSID", "ER30010", "COMPLETED EDUCATION 68"),
]
VARS = [Variable(f"{d}:{n}", d, n, l, Coverage([1972])) for d, n, l in LABELS]


def _index():
    ix = InvertedIndex()
    for v in VARS:
        ix.add(v.var_id, f"{v.name} {v.label}")
    return ix


def test_index_matches_flat_scan():
    ix = _index()
    for q in ["highest", "highest degree", "relation", "reference person", "completed education",
              "health condition", "head", "school", "nothing here", "68"]:
        assert ix.search(q) == flat_search(VARS, q), q


def test_tokenize_normalizes_case_and_punctuation():
    assert tokenize("Relation-to Reference PERSON") == tokenize("relation to reference person") \
        == ["relation", "reference", "person"]
    assert "68" not in tokenize("HEAD 68")


def test_search_empty_and_stopword_queries():
    ix = _index()
    assert ix.search("") == set()
    assert ix.search("the of a") == set()
    assert ix.search("zzzz") == set()
    assert flat_search(VARS, "the of") == set()


def test_and_semantics():
    ix = _index()
    assert ix.search("highest") == {"GSS:educ", "GSS:degree"}
    assert ix.search("highest degree") == {"GSS:degree"}
