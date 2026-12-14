"""Ingest: three raw formats (fixed-width ASCII, two flavours of xlsx) -> tidy frames."""
import re
import zipfile

import pandas as pd
import pytest

from harmonizer.ingest.brfss import BRFSS_FIELDS, extract_brfss
from harmonizer.ingest.meps import MEPS_FIELDS, extract_meps
from harmonizer.ingest.psid import PSID_FIELDS, extract_psid, sanitize_psid_xlsx
from harmonizer.models import SchemaValidationError

RECORD_LEN = 2111


def _brfss_line(**values):
    """Build one fixed-width BRFSS record with the given variables set."""
    buf = [" "] * RECORD_LEN
    for name, raw in values.items():
        start, length = BRFSS_FIELDS[name]
        text = str(raw).rjust(length)
        buf[start - 1:start - 1 + length] = list(text[:length])
    return "".join(buf)


@pytest.fixture
def brfss_asc(tmp_path):
    p = tmp_path / "mini.ASC"
    p.write_text("\n".join([
        _brfss_line(_STATE="01", SEXVAR=1, GENHLTH=1, MEDCOST1=2, BPHIGH6=3, CVDINFR4=2,
                    CVDCRHD4=2, CVDSTRK3=2, ASTHMA3=2, DIABETE4=3, _HLTHPL1=1,
                    _AGEG5YR="07", _LLCPWT="1006.30183"),
        _brfss_line(_STATE="02", SEXVAR=2, GENHLTH=5, MEDCOST1=1, BPHIGH6=1, CVDINFR4=1,
                    CVDCRHD4=7, CVDSTRK3=9, ASTHMA3=1, DIABETE4=1, _HLTHPL1=2,
                    _AGEG5YR="13", _LLCPWT="852.179702"),
    ]) + "\n")
    return p


def test_brfss_reads_declared_fields_only(brfss_asc):
    df = extract_brfss(brfss_asc)
    assert list(df.columns) == list(BRFSS_FIELDS)
    assert len(df) == 2


def test_brfss_values_land_in_the_right_columns(brfss_asc):
    df = extract_brfss(brfss_asc)
    assert df.loc[0, "GENHLTH"] == 1 and df.loc[1, "GENHLTH"] == 5
    assert df.loc[0, "DIABETE4"] == 3 and df.loc[1, "DIABETE4"] == 1
    assert df.loc[1, "CVDSTRK3"] == 9
    assert df.loc[0, "_AGEG5YR"] == 7


def test_brfss_weight_is_float_not_truncated(brfss_asc):
    assert extract_brfss(brfss_asc).loc[0, "_LLCPWT"] == pytest.approx(1006.30183)


def test_brfss_chunking_matches_single_pass(brfss_asc):
    a = extract_brfss(brfss_asc, chunksize=1)
    b = extract_brfss(brfss_asc, chunksize=1000)
    pd.testing.assert_frame_equal(a, b)


def test_brfss_blank_field_becomes_na(tmp_path):
    p = tmp_path / "blank.ASC"
    p.write_text(_brfss_line(_STATE="01", GENHLTH=1) + "\n")
    assert pd.isna(extract_brfss(p).loc[0, "DIABETE4"])


def _xlsx(path, columns, rows):
    pd.DataFrame(rows, columns=columns).to_excel(path, index=False)
    return path


def test_meps_selects_declared_columns(tmp_path):
    p = _xlsx(tmp_path / "h.xlsx", list(MEPS_FIELDS) + ["UNUSED1", "UNUSED2"],
              [[1] * len(MEPS_FIELDS) + [9, 9]])
    df = extract_meps(p)
    assert list(df.columns) == list(MEPS_FIELDS)


def test_meps_missing_column_raises_schema_error(tmp_path):
    cols = [c for c in MEPS_FIELDS if c != "STRKDX"]
    p = _xlsx(tmp_path / "bad.xlsx", cols, [[1] * len(cols)])
    with pytest.raises(SchemaValidationError, match="STRKDX"):
        extract_meps(p)


def test_psid_missing_column_raises_schema_error(tmp_path):
    cols = [c for c in PSID_FIELDS if c != "ER84587"]
    p = _xlsx(tmp_path / "bad.xlsx", cols, [[1] * len(cols)])
    with pytest.raises(SchemaValidationError, match="ER84587"):
        extract_psid(p)


def test_psid_selects_declared_columns(tmp_path):
    p = _xlsx(tmp_path / "ok.xlsx", list(PSID_FIELDS) + ["ER30000"],
              [[1] * len(PSID_FIELDS) + [2]])
    assert list(extract_psid(p).columns) == list(PSID_FIELDS)


def test_psid_sanitizer_strips_nonstandard_sheet_attributes(tmp_path):
    """PSID Data Center workbooks carry synchVertical, which openpyxl refuses to parse."""
    good = _xlsx(tmp_path / "src.xlsx", list(PSID_FIELDS), [[1] * len(PSID_FIELDS)])
    broken = tmp_path / "broken.xlsx"
    zin = zipfile.ZipFile(good)
    with zipfile.ZipFile(broken, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/"):
                data = data.replace(b"<sheetPr", b'<sheetPr synchVertical="1"', 1) \
                    if b"<sheetPr" in data else \
                    data.replace(b"<sheetData", b'<sheetPr synchVertical="1"/><sheetData', 1)
            zout.writestr(item, data)
    with pytest.raises(TypeError):
        pd.read_excel(broken)
    cleaned = sanitize_psid_xlsx(broken, tmp_path / "clean.xlsx")
    assert not re.search(rb"synchVertical",
                         zipfile.ZipFile(cleaned).read("xl/worksheets/sheet1.xml"))
    assert list(extract_psid(broken).columns) == list(PSID_FIELDS)
