#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""List where a tracked file uses a phrase that claims external validation.

The phrases are the ones that ``validate_release_records.py`` refuses in a pending record, plus three wordings of the
same claim. Upper case, line breaks and quote marks of Markdown do not hide a phrase. A hit is not a fault: policy text, a
negation, a quotation or a test can use the words, so somebody reads each one. Text that is worded in another way is
not found.

    python3 scripts/search_validation_claims.py [phrase ...]

More phrases can be given. Prints ``path:line: text`` for each hit and the count. Exit status 0, also with hits.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.validate_release_records import PROHIBITED_PENDING_PHRASES

EQUIVALENT_PHRASES = ("externally validated", "externally reproduced", "independent validation completed")


def pattern(phrases) -> re.Pattern[str]:
    return re.compile("|".join(r"[\s>*_#-]+".join(map(re.escape, phrase.split())) for phrase in phrases), re.IGNORECASE)


def hits(text: str, phrases) -> list[int]:
    """The line numbers where one of the phrases starts."""
    return [text.count("\n", 0, match.start()) + 1 for match in pattern(phrases).finditer(text)]


def main(argv: list[str]) -> int:
    phrases = (*PROHIBITED_PENDING_PHRASES, *EQUIVALENT_PHRASES, *argv)
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout.split(b"\0")
    count = files = 0
    for name in filter(None, (raw.decode("utf-8", "surrogateescape") for raw in names)):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        found = hits(text, phrases)
        lines = text.split("\n") if found else []
        for number in found:
            print(f"{name}:{number}: {lines[number - 1].strip()[:200]}")
        count, files = count + len(found), files + bool(found)
    print(f"{count} hits in {files} files; read each one")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
