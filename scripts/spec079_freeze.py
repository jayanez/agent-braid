# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-079 T007 (REQ-008, REQ-011): freeze the v4 protocol, split, builder, Gate 0 report and pinned plugin.

Writes ``prompts/FREEZE-v4.json``. It refuses unless the tree is clean apart from the freeze's own files, the
current commit is the ``origin/develop`` tip, the committed split equals a fresh build, a fresh Gate 0 equals
the committed passing report, and no frozen SPEC-069 or SPEC-078 path changed. The freeze commit is the pinned plugin commit (OD-D):
it holds the T001 refusal, the T002 descriptions and the analyze skill the v4 arm measures.

Where the record is checked (2026-12-24 amendment, ``evidence/owner-decision-20261224-freeze-check.md``). The
record binds 14 paths. Nine are the protocol, the split, its builder, Gate 0 and the scorer: a run reads them from
the checkout, so ``check_freeze`` compares the working tree with their recorded digests. Five are product files
(``PRODUCT``): a v4 run never reads them from the checkout, it measures the plugin built from the pinned commit. For
those ``built_problems`` compares the files inside that built plugin with the recorded digests, and the working
tree is not compared, so a later product fix on develop does not break the freeze. The record is unchanged.

    python -m scripts.spec079_freeze           # write the v4 freeze on a develop commit
    python -m scripts.spec079_freeze --check   # exit 1 unless the committed v4 freeze matches the files
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = "specs/079-kind-choice-tool-fix"
FREEZE = f"{SPEC}/prompts/FREEZE-v4.json"
SCHEMA = "braid-lightning-v4-freeze/v0.1"
SPLIT = f"{SPEC}/prompts/v4-test.json"
GATE0 = f"{SPEC}/evidence/gate0-v4-report.json"
SKILL = "integrations/agent-braid/skills/agent-braid-analyze/SKILL.md"

# What the v4 arm and its scoring depend on, each bound by sha256 in the record. The plugin itself is pinned by
# the freeze commit. The files a run reads from the checkout are compared with the working tree; the product files
# (``PRODUCT`` below) are compared inside the plugin built from the pinned commit.
BOUND = (
    f"{SPEC}/evaluation-protocol.md",
    SPLIT,
    GATE0,
    "scripts/spec079_build_v4.py",
    "scripts/spec078_build_set.py",   # fact generator and footprint rule the v4 builder uses
    "scripts/spec078_gate0.py",
    "scripts/spec069_scoring.py",     # the unchanged scorer
    "scripts/spec069_fixture_workspace.py",
    "agent_braid/lightning_heldout_v2.py",  # OD-1 analysis
    "agent_braid/tooling_mcp.py",     # T001 refusal and T002 descriptions
    "agent_braid/analysis.py",
    "agent_braid/units.py",
    "agent_braid/analyze_work_schema.py",
    SKILL,
)

# The bound files that are product: the four tool modules and the analyze skill. A v4 run measures them as the
# plugin built from the pinned commit carries them, never as the checkout holds them. ``check_freeze`` and
# ``boundary_problems`` therefore leave them out, and ``built_problems`` checks them in the built plugin.
PRODUCT = (
    "agent_braid/tooling_mcp.py",
    "agent_braid/analysis.py",
    "agent_braid/units.py",
    "agent_braid/analyze_work_schema.py",
    SKILL,
)
# Layout of the plugin the pinned commit builds (its ``scripts/build_native_plugin.py`` and ``build_support.py``).
SITE_PACKAGES = "lib/python3.12/site-packages"
BUNDLED_SKILL = "agent_braid/tooling_assets/skills/agent-braid-analyze/SKILL.md"  # byte copy inside the wheel
CANONICAL_SKILL_NAME = "agent-braid-analyze"

# Closed records that SPEC-079 must not change (REQ-011). Each maps a freeze record to the files it binds.
SPEC069_FREEZE = "specs/069-aim-request-authoring/prompts/FREEZE.json"
SPEC078_FREEZE = "specs/078-lightning-heldout-v2/prompts/FREEZE.json"
SPEC078_FREEZE_V3 = "specs/078-lightning-heldout-v2/prompts/FREEZE-v3.json"
RECORDS = (SPEC069_FREEZE, SPEC078_FREEZE, SPEC078_FREEZE_V3)


# Dated owner amendments to the v4 freeze, append-only. FREEZE-v4.json stays the record merged in #1643 (its anchor,
# ``lightning_heldout_v4.FREEZE_SHA256``, is unchanged). Each amendment lets one bound path move from the digest it
# holds to exactly one new digest, under the owner decision it names. The v4 arm measures the plugin built from the
# pinned commit (OD-D), so a v4 run still sees the frozen bytes. Since the 2026-12-24 amendment the working tree is
# not compared for product files, so this entry no longer gates the checkout; its two digests are still the ones the
# scored-once rule (``lightning_heldout_v4.skill_digests``) and SPEC-090 ``arms.json`` accept. Other bound files
# hold their frozen digest only.
AMENDMENTS = (
    {"date": "2026-11-29",
     "owner": "jayanez",
     "path": SKILL,
     "from": "8fb7c5cd75004b85a7064c69abc718c15ee50db580c648d3c06e80721409002f",
     "to": "c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41",
     "decision": f"{SPEC}/evidence/owner-decision-20261129-refreeze.md",
     "reason": "SPEC-080 T014 (#1659): the front-matter line `license: CC-BY-SA-4.0` moves under `metadata:`; "
               "the skill body, the tool contract and the v4 prompt set are unchanged"},
)


class FreezeError(ValueError):
    pass


def amended(path: str, digest: str) -> frozenset[str]:
    """``digest`` and every digest the dated amendments chain from it for ``path``, in order."""
    chain = [digest]
    for amendment in AMENDMENTS:
        if amendment["path"] == path and amendment["from"] == chain[-1]:
            chain.append(amendment["to"])
    return frozenset(chain)


def accepted(record: dict) -> dict[str, frozenset[str]]:
    """Every digest each bound path may hold: its frozen digest, then the ``to`` of each amendment, in order.

    Refuses an amendment that does not extend the chain of a path the v4 freeze binds.
    """
    allowed = {path: amended(path, digest) for path, digest in record["files"].items()}
    for amendment in AMENDMENTS:
        if (amendment["path"] not in allowed or not re.fullmatch(r"[0-9a-f]{64}", amendment["to"])
                or {amendment["from"], amendment["to"]} - allowed[amendment["path"]]):
            raise FreezeError(f"the {amendment['date']} amendment of {amendment['path']} does not follow the v4 freeze")
    return allowed


def sha256(root: Path, path: str) -> str:
    return hashlib.sha256((root / path).read_bytes()).hexdigest()


def frozen_paths(root: Path) -> dict[str, str]:
    """Every path a closed SPEC-069 or SPEC-078 freeze binds, with the hash it binds.

    The SPEC-078 v3 freeze supersedes the v2 freeze for any path both bind: the analyze skill changed in SPEC-078
    T012 (before SPEC-079) and was re-frozen in v3, so the v3 hash is the one that must still hold. A dated v4
    amendment (``AMENDMENTS``) supersedes it in turn for the one path it names, which ``boundary_problems`` accepts.
    """
    spec069 = json.loads((root / SPEC069_FREEZE).read_text("utf-8"))["records"][-1]["files"]
    v2 = json.loads((root / SPEC078_FREEZE).read_text("utf-8"))["files"]
    v3 = json.loads((root / SPEC078_FREEZE_V3).read_text("utf-8"))["files"]
    return {**spec069, **v2, **v3}


def boundary_problems(root: Path, records: dict[str, str]) -> list[str]:
    """REQ-011 / SC-014: the closed freeze records and every non-product path they bind are unchanged.

    The one product path those records bind is the analyze skill. The records keep its digest; the working tree
    copy is not compared (see ``PRODUCT``).
    """
    problems = [f"{path} changed after the SPEC-079 freeze" for path, digest in records.items()
                if not (root / path).is_file() or sha256(root, path) != digest]
    for path, digest in frozen_paths(root).items():
        if path in PRODUCT:
            continue
        if not (root / path).is_file() or sha256(root, path) not in amended(path, digest):
            problems.append(f"{path} differs from its SPEC-069/078 freeze")
    return problems


def _digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() and not path.is_symlink() else None


def built_problems(plugin: Path, record: dict) -> list[str]:
    """Where the plugin built from the pinned commit departs from the product digests ``record`` binds.

    Every runtime the build carries must hold the four product modules and the canonical analyze skill the wheel
    bundles at their recorded digests, and there must be at least one runtime. The packaged skill a host loads is
    rewritten by the build (SPEC-054), so its bytes never equal the record: the build's provenance must name the
    recorded digest as the canonical one, and the packaged file must be the one that provenance names. Only the
    frozen digest is accepted here, never a dated amendment's: the pinned commit holds the frozen bytes.

    Each problem starts with the bound path it is about.
    """
    plugin = Path(plugin)
    files = record["files"]
    modules = [path for path in PRODUCT if path != SKILL]
    runtimes = sorted(path for path in (plugin / "runtime").iterdir() if path.is_dir()) \
        if (plugin / "runtime").is_dir() else []
    sites = [(runtime.name, runtime / SITE_PACKAGES) for runtime in runtimes]
    if not any(site.is_dir() for _, site in sites):
        return [f"{modules[0]}: the built plugin carries no runtime, so no product file can be checked"]
    problems = []
    for name, site in sites:
        if not site.is_dir():
            problems.append(f"{modules[0]}: the {name} runtime of the built plugin has no site-packages")
            continue
        for path in modules:
            if _digest(site / path) != files[path]:
                problems.append(f"{path} in the {name} runtime of the built plugin differs from the v4 freeze")
        if _digest(site / BUNDLED_SKILL) != files[SKILL]:
            problems.append(f"{SKILL} bundled in the {name} runtime of the built plugin differs from the v4 freeze")
    try:
        provenance = json.loads((plugin / "provenance.json").read_text("utf-8"))
        entries = [entry for entry in provenance["skillNaming"]["skills"]
                   if entry.get("canonicalName") == CANONICAL_SKILL_NAME]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        entries = []
    if len(entries) != 1:
        problems.append(f"{SKILL}: the built plugin's provenance does not name one analyze skill")
        return problems
    entry = entries[0]
    if entry.get("canonicalSha256") != files[SKILL]:
        problems.append(f"{SKILL}: the built plugin was packaged from a skill that differs from the v4 freeze")
    name = entry.get("packagedName")
    packaged = _digest(plugin / "skills" / name / "SKILL.md") \
        if isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) else None
    if packaged is None or packaged != entry.get("packagedSha256"):
        problems.append(f"{SKILL}: the packaged skill of the built plugin is not the one its provenance names")
    return problems


def check_built(plugin: Path, record: dict) -> None:
    problems = built_problems(plugin, record)
    if problems:
        raise FreezeError("; ".join(problems))


def record(root: Path, commit: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise FreezeError("the freeze names a full develop commit")
    from agent_braid import __version__
    return {"schema": SCHEMA, "commit": commit, "pluginCommit": commit, "pluginVersion": __version__,
            "files": {path: sha256(root, path) for path in BOUND},
            "closedRecords": {path: sha256(root, path) for path in RECORDS}}


def load(root: Path) -> dict:
    path = root / FREEZE
    if not path.is_file():
        raise FreezeError("v4 is not frozen; v4 runs are refused")
    value = json.loads(path.read_text("utf-8"))
    if (value.get("schema") != SCHEMA or set(value.get("files") or {}) != set(BOUND)
            or set(value.get("closedRecords") or {}) != set(RECORDS) or value.get("pluginCommit") != value.get("commit")
            or not re.fullmatch(r"[0-9a-f]{40}", str(value.get("commit")))):
        raise FreezeError("unknown v4 freeze record")
    return value


def check_freeze(root: Path) -> dict:
    """The record is the known one, its amendments follow it, and every bound file a run reads from the checkout
    holds its recorded digest. Product files are checked in the built plugin (``built_problems``)."""
    value = load(root)
    allowed = accepted(value)
    changed = [path for path in BOUND if path not in PRODUCT
               and (not (root / path).is_file() or sha256(root, path) not in allowed[path])]
    if changed:
        raise FreezeError(f"{', '.join(changed)} differs from the v4 freeze")
    problems = boundary_problems(root, value["closedRecords"])
    if problems:
        raise FreezeError("; ".join(problems))
    return value


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()


def render(value: dict) -> str:
    return json.dumps(value, indent=1, sort_keys=True) + "\n"


# The freeze lands in one PR with its own tooling, so only these paths may differ from the develop tip while it
# is written. None of them is bound, so every bound byte is the committed byte at the freeze commit.
OWN = ("scripts/spec079_freeze.py", "tests/test_spec079_boundaries.py", FREEZE, f"{SPEC}/tasks.md")


def write() -> int:
    status = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all"],
                            capture_output=True, text=True, check=True).stdout
    dirty = [line[3:] for line in status.splitlines()]
    if any(path not in OWN for path in dirty):
        print("refused: the freeze needs a clean tree apart from its own files", file=sys.stderr)
        return 1
    _git("fetch", "-q", "origin", "develop")
    commit = _git("rev-parse", "HEAD")
    if commit != _git("rev-parse", "origin/develop"):
        print("refused: the freeze is made on the origin/develop tip", file=sys.stderr)
        return 1
    from scripts import spec079_build_v4 as v4
    if (ROOT / SPLIT).read_text("utf-8") != v4.render(v4.build()):
        print("refused: the committed v4 split differs from a fresh build", file=sys.stderr)
        return 1
    committed = json.loads((ROOT / GATE0).read_text("utf-8"))
    fresh = json.loads(json.dumps(v4.gate0(json.loads((ROOT / SPLIT).read_text("utf-8"))["cases"]), sort_keys=True))
    if not committed.get("passed") or fresh != committed:
        print("refused: Gate 0 on v4 does not pass or differs from the committed report", file=sys.stderr)
        return 1
    problems = boundary_problems(ROOT, {path: sha256(ROOT, path) for path in RECORDS})
    if problems:
        print("refused: " + "; ".join(problems), file=sys.stderr)
        return 1
    (ROOT / FREEZE).write_text(render(record(ROOT, commit)), encoding="utf-8")
    print(f"wrote {FREEZE} at {commit}")
    return 0


def check() -> int:
    try:
        value = check_freeze(ROOT)
    except FreezeError as error:
        print(f"v4 freeze broken: {error}", file=sys.stderr)
        return 1
    print(f"v4 freeze holds at {value['commit']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    return check() if args.check else write()


if __name__ == "__main__":
    sys.exit(main())
