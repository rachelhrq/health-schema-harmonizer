import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "find_in_codebook.py"


def test_finds_a_variable_entry_with_context(tmp_path):
    doc = tmp_path / "codebook.txt"
    doc.write_text("intro\nDIABETE4  Ever told you had diabetes\n1 Yes\n3 No\nGENHLTH other\n")
    out = subprocess.run([sys.executable, "-I", str(SCRIPT), str(doc), "DIABETE4", "--after", "2"],
                         capture_output=True, text=True, check=True).stdout
    assert "DIABETE4" in out and "1 Yes" in out and "GENHLTH" not in out


def test_reports_when_the_variable_is_absent(tmp_path):
    doc = tmp_path / "codebook.txt"
    doc.write_text("nothing here\n")
    run = subprocess.run([sys.executable, "-I", str(SCRIPT), str(doc), "NOPE"],
                         capture_output=True, text=True)
    assert run.returncode == 1 and "not found" in run.stdout.lower()
