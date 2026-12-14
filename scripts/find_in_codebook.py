"""Print a variable's entry from a codebook (PDF, HTML or text), so lineage is checked, not recalled.

Usage:  python scripts/find_in_codebook.py <file> <VARNAME> [--after N] [--max M]
Needs ``pdftotext`` (poppler) for PDF files.
"""
from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path


def read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return subprocess.run(["pdftotext", "-layout", str(path), "-"],
                              capture_output=True, text=True, check=True).stdout
    raw = path.read_text(errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        raw = html.unescape(re.sub(r"<[^>]+>", "\n", raw))
    return raw


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("variable")
    ap.add_argument("--after", type=int, default=14, help="lines of context after a match")
    ap.add_argument("--max", type=int, default=3, help="most matches to print")
    args = ap.parse_args()
    lines = read_text(args.file).splitlines()
    pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(args.variable)}(?![A-Za-z0-9_])")
    hits = [i for i, line in enumerate(lines) if pattern.search(line)]
    if not hits:
        print(f"{args.variable}: not found in {args.file.name}")
        return 1
    for i in hits[: args.max]:
        print(f"--- {args.file.name} line {i + 1}")
        print("\n".join(lines[i: i + 1 + args.after]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
