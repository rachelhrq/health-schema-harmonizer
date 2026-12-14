"""Study-level metadata: what each survey wave is, so a series can say what changed."""
from harmonizer.studies import load_studies


def test_study_metadata_loads_and_has_citation():
    studies = load_studies()
    assert studies, "no study metadata loaded"
    for (survey, wave), meta in studies.items():
        assert meta.survey == survey and meta.wave == wave
        assert meta.citation.strip(), f"{survey} {wave} has no citation"
        assert meta.weight_variable.strip(), f"{survey} {wave} has no weight variable"


def test_known_base_wave_weights():
    studies = load_studies()
    assert studies[("MEPS", 2023)].weight_variable == "PERWT23F"
    assert studies[("BRFSS", 2023)].weight_variable == "_LLCPWT"
    assert studies[("NHIS", 2023)].weight_variable == "WTFA_A"
    assert studies[("PSID", 2023)].weight_variable == "ER35265"
