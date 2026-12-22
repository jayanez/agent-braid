"""Statement-only rebuild with the committed oracle (owner choice 2026-12-16, OD-27 deviation)."""
import json, re, sys
from pathlib import Path
sys.path[:0] = ["scripts", "."]
import har_corpus_tasks as b
C = b.CORPUS
cands = {f"pr-{e['pr']}": (e, m) for e, m in b.public_candidates(C / "inventory.json", C / "manifest.json")}
for t in sys.argv[1:]:
    rec = json.loads((C / "tasks" / f"{t}.json").read_text())
    d = C / "tasks" / t
    old = (d / "statement.md").read_text()
    m = re.search(r"Reported behaviours:\n\n((?:- .*\n)+)", old)
    reported = [l[2:] for l in m.group(1).splitlines()] if m else [re.search(r"Reported behaviour: (.*)\.\n", old).group(1)]
    entry, mt = cands[t]
    info = b.write_task(entry, mt, (d / "tests.patch").read_bytes(), (d / "reference-solution.patch").read_bytes(),
                        rec["oracle"]["failToPass"], rec["oracle"]["passToPass"], C, reported)
    new = json.loads((C / "tasks" / f"{t}.json").read_text())
    assert new["oracle"] == rec["oracle"] and new["canaryId"] == rec["canaryId"]
    assert new["referenceSolutionSha256"] == rec["referenceSolutionSha256"]
    print(t, info["recordSha256"])
