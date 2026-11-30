# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 host scan: find literal host collections and record the differential baseline.

The scan walks every ``*.py`` file under ``agent_braid/`` and ``scripts/`` and reports each tuple, list,
set and dictionary (by its keys) that holds two or more host identifiers (``codex``, ``claude``,
``claude-code``, ``opencode``) as string constants. Each collection is then classified against the
plan of SPEC-087 (``specs/087-host-registry/plan.md``): a numbered plan site, or one of the ten
exception files with its recorded reason. A collection that is neither is unclassified and fails the
scan. T002 records the baseline with it; T007 reuses it for the guard test.

    python3 scripts/host_scan.py check            # exit 1 when a collection is unclassified
    python3 scripts/host_scan.py baseline --output specs/087-host-registry/evidence/t002-baseline.json
    python3 scripts/host_scan.py compare BEFORE.json AFTER.json   # exit 1 on a non-exempt difference

``baseline`` also derives every capability's members, order and stored spelling from the classified
sites, compares them with the plan's membership table, records the SHA-256 of the packaged
``hosts.json`` and runs the fixture commands of each surface. It fails when a plan site is missing, a
site's observable order or spelling disagrees with the table, or a collection is unclassified.

Fixture commands run under a fixed root (``--fixture-root``, default ``<tempdir>/agent-braid-host-scan``)
with ``HOME`` and ``AGENT_BRAID_HOME`` inside it, so their bytes repeat on the same machine. Paths are
recorded with the root, repository and interpreter replaced by ``$ROOT``, ``$REPO`` and ``$PYTHON``;
digests the commands compute over paths are only comparable on the same machine and root. The scan is
structural: it does not observe that any host works, and a host list built dynamically is not seen.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRECTORIES = ("agent_braid", "scripts")
HOST_VALUES = frozenset({"codex", "claude", "claude-code", "opencode"})
ALIASES = {"claude": "claude-code"}
HOSTS_JSON = "integrations/agent-braid/hosts.json"
SCHEMA = "agent-braid-host-scan-baseline/v1"
MAX_TEXT_BYTES = 16 * 1024


@dataclass(frozen=True)
class Collection:
    """One literal collection with two or more host identifiers, in source order."""

    path: str
    line: int
    kind: str
    context: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class Site:
    """One expected collection of a numbered plan site; ``ordered`` when its order is observable."""

    site: int
    path: str
    kind: str
    values: tuple[str, ...]
    capability: str
    ordered: bool


# Plan sites 2 to 26 (site 1 is hosts.json, checked by hash and content). One entry per collection; a
# file with several collections of the same values lists each. Order is observable where the collection
# is iterated, serialized, listed or compared as a sequence; sets and lookup-only tables are key sets, and
# rows 14, 15 and 18 are membership tests (plan, membership table).
SITES = (
    Site(2, "agent_braid/plugin_cli.py", "tuple", ("codex", "claude", "opencode"), "plugin-assets", True),
    Site(3, "agent_braid/tooling_cli.py", "tuple", ("codex", "claude", "opencode"), "plugin-assets", True),
    Site(4, "agent_braid/tooling_install.py", "dict", ("codex", "claude", "opencode"), "plugin-assets", False),
    Site(4, "agent_braid/tooling_install.py", "list", ("codex", "claude", "opencode"), "plugin-assets", True),
    Site(5, "scripts/build_native_plugin.py", "list", ("codex", "claude", "opencode"), "plugin-assets", True),
    Site(6, "scripts/reproduce_native_plugin.py", "list", ("codex", "claude", "opencode"), "plugin-assets", True),
    Site(7, "agent_braid/tooling_hosts.py", "set", ("codex", "claude-code"), "tooling-measurement", False),
    Site(8, "agent_braid/tooling_evaluation.py", "tuple", ("codex", "claude-code"), "tooling-measurement", True),
    Site(9, "agent_braid/tooling_human_audit.py", "tuple", ("codex", "claude-code"), "tooling-measurement", True),
    Site(10, "agent_braid/tooling_subscription_estimate.py", "set", ("codex", "claude-code"), "tooling-measurement", False),
    Site(11, "agent_braid/tooling_subscription.py", "dict", ("codex", "claude-code"), "tooling-measurement", False),
    Site(12, "agent_braid/tooling_interface_observer.py", "dict", ("codex", "claude-code"), "tooling-measurement", False),
    Site(13, "agent_braid/tooling_model_identity.py", "dict", ("codex", "claude-code"), "tooling-measurement", False),
    Site(13, "agent_braid/tooling_model_identity.py", "dict", ("codex", "claude-code"), "tooling-measurement", False),
    Site(13, "agent_braid/tooling_model_identity.py", "dict", ("codex", "claude-code"), "tooling-measurement", False),
    Site(14, "agent_braid/tooling_host_events.py", "tuple", ("codex", "claude"), "host-events", False),
    Site(14, "agent_braid/tooling_host_events.py", "tuple", ("codex", "claude"), "host-events", False),
    Site(15, "agent_braid/tooling_incremental_usage.py", "tuple", ("claude", "codex"), "host-events", False),
    Site(15, "agent_braid/tooling_incremental_usage.py", "tuple", ("claude", "codex"), "host-events", False),
    Site(16, "agent_braid/lightning_config.py", "tuple", ("claude-code", "opencode"), "lightning-run", True),
    Site(17, "agent_braid/lightning_schema.py", "tuple", ("claude-code", "opencode"), "lightning-run", True),
    Site(18, "agent_braid/lightning_export.py", "tuple", ("claude-code", "opencode"), "lightning-run", False),
    Site(19, "agent_braid/lightning_runner.py", "dict", ("claude-code", "opencode"), "lightning-run", False),
    Site(19, "agent_braid/lightning_runner.py", "dict", ("claude-code", "opencode"), "lightning-run", False),
    Site(19, "agent_braid/lightning_runner.py", "dict", ("claude-code", "opencode"), "lightning-run", False),
    Site(20, "agent_braid/lightning_hosts.py", "dict", ("claude-code", "codex", "opencode"), "lightning-tool-classes", False),
    Site(20, "agent_braid/lightning_hosts.py", "dict", ("claude-code", "opencode", "codex"), "lightning-tool-classes", False),
    Site(21, "agent_braid/harness_hosts.py", "tuple", ("claude", "codex"), "harness-gated", True),
    Site(22, "agent_braid/harness_components.py", "tuple", ("claude", "codex", "opencode"), "harness-inventory", True),
    Site(22, "agent_braid/harness_components.py", "tuple", ("claude", "codex"), "harness-gated", True),
    Site(23, "agent_braid/harness_components.py", "dict", ("claude", "codex", "opencode"), "harness-inventory", True),
    Site(24, "agent_braid/harness_hooks.py", "dict", ("claude", "codex"), "harness-gated", False),
    Site(25, "agent_braid/view_cli.py", "tuple", ("claude", "codex"), "viewer-hosts", True),
    Site(26, "agent_braid/view_loom.py", "tuple", ("claude", "codex"), "viewer-hosts", True),
)

# The ten exception files of the plan, each with the reason the owner confirmed at T001 (OD-5).
_SPEC069 = ("SPEC-069 and SPEC-072 measurement driver: host-keyed tables and REQUIRED_HOSTS tied to recorded "
            "held-out evidence; SPEC-088 migrates what it touches.")
_SPEC_KIT = "Spec Kit agent integrations (codex, claude assistants of the Spec Kit tooling), not Agent Braid hosts."
EXCEPTIONS = {
    "scripts/spec069_native_runs.py": _SPEC069,
    "scripts/spec069_scoring.py": _SPEC069,
    "scripts/spec069_capture_t005_evidence.py": _SPEC069,
    "scripts/spec069_host_probe.py": _SPEC069,
    "scripts/run_m45_skills_acceptance.py": "Closed M4.5 acceptance checklist producer bound to recorded receipts.",
    "scripts/spec066_t030_receipt.py": "Receipt field names (claudeCode, codex, opencode), not a host collection.",
    "scripts/spec_kit.py": _SPEC_KIT,
    "scripts/test_spec_kit_integration.py": _SPEC_KIT,
    "scripts/validate_spec_kit.py": _SPEC_KIT,
    "scripts/validate_m0_closure.py": _SPEC_KIT,
}

# The two modules that own host lists by definition: the registry (T003) and this scan's own record of
# the plan. Their collections are not scanned.
OWNERS = {
    "agent_braid/host_registry.py": "The host registry (SPEC-087 T003): the one place that names the hosts.",
    "scripts/host_scan.py": "This scan's own record of the plan's sites, membership table and fixtures.",
}

# The plan's membership table (REQ-006): canonical members in order, and the stored spelling of each.
CAPABILITIES = {
    "plugin-assets": (("codex", "claude-code", "opencode"), ("codex", "claude", "opencode")),
    "tooling-measurement": (("codex", "claude-code"), ("codex", "claude-code")),
    "host-events": (("codex", "claude-code"), ("codex", "claude")),
    "lightning-run": (("claude-code", "opencode"), ("claude-code", "opencode")),
    "lightning-tool-classes": (("claude-code", "codex", "opencode"), ("claude-code", "codex", "opencode")),
    "harness-gated": (("claude-code", "codex"), ("claude", "codex")),
    "harness-inventory": (("claude-code", "codex", "opencode"), ("claude", "codex", "opencode")),
    "viewer-hosts": (("claude-code", "codex"), ("claude", "codex")),
}
# The plan's stored spelling by surface (REQ-005): the capabilities each surface writes.
SURFACES = {
    "plugin-assets": ("plugin-assets",),
    "tooling": ("tooling-measurement",),
    "host-events": ("host-events",),
    "lightning": ("lightning-run", "lightning-tool-classes"),
    "harness": ("harness-gated", "harness-inventory"),
    "viewer": ("viewer-hosts",),
}


class ScanError(Exception):
    """The tree or the baseline disagrees with the plan."""


def canonical(value: str) -> str:
    return ALIASES.get(value, value)


def _context(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    """Name the nearest assignment target, call keyword or function around a collection."""
    names: list[str] = []
    current = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, ast.keyword) and parent.arg and not names:
            names.append(parent.arg)
        elif isinstance(parent, (ast.Assign, ast.AnnAssign)) and not names:
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            names.append(",".join(ast.unparse(target) for target in targets))
        elif isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.insert(0, parent.name)
            break
        current = parent
    return ":".join(names) or "<module>"


def scan_source(source: str, path: str) -> list[Collection]:
    tree = ast.parse(source, filename=path)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            elements = node.elts
        elif isinstance(node, ast.Dict):
            elements = [key for key in node.keys if key is not None]
        else:
            continue
        values = tuple(element.value for element in elements
                       if isinstance(element, ast.Constant) and element.value in HOST_VALUES)
        if len(values) >= 2:
            found.append(Collection(path, node.lineno, type(node).__name__.lower(), _context(node, parents), values))
    return sorted(found, key=lambda item: (item.line, item.kind, item.values))


def scan(root: Path = ROOT) -> list[Collection]:
    found = []
    for directory in SCAN_DIRECTORIES:
        for file in sorted((root / directory).rglob("*.py")):
            relative = file.relative_to(root).as_posix()
            if relative in OWNERS:
                continue
            found.extend(scan_source(file.read_text(encoding="utf-8"), relative))
    return found


def classify(collections: list[Collection], sites: tuple[Site, ...] = SITES,
             exceptions: dict[str, str] = EXCEPTIONS) -> dict:
    """Match each collection to an unused plan site of its file with the same values, or an exception file."""
    remaining = list(sites)
    matched: list[tuple[Collection, Site]] = []
    excepted: list[Collection] = []
    unclassified: list[Collection] = []
    for item in collections:
        if item.path in exceptions:
            excepted.append(item)
            continue
        site = next((site for site in remaining if (site.path, site.kind, site.values) == (item.path, item.kind, item.values)), None)
        if site is None:
            unclassified.append(item)
        else:
            remaining.remove(site)
            matched.append((item, site))
    return {"sites": matched, "exceptions": excepted, "unclassified": unclassified, "missing": remaining}


def derive_capabilities(matched: list[tuple[Collection, Site]]) -> dict:
    """Members, order and stored spelling of each capability, from the classified sites."""
    derived = {}
    for name, (members, spelling) in CAPABILITIES.items():
        rows = [(item, site) for item, site in matched if site.capability == name]
        if not rows:
            raise ScanError(f"capability {name}: no site found")
        expected = dict(zip(members, spelling))
        problems = []
        for item, site in rows:
            canon = tuple(canonical(value) for value in item.values)
            if set(canon) != set(members) or len(canon) != len(members):
                problems.append(f"{item.path}:{item.line} members {list(item.values)}")
            elif site.ordered and canon != members:
                problems.append(f"{item.path}:{item.line} order {list(item.values)}")
            elif any(expected[canonical(value)] != value for value in item.values):
                problems.append(f"{item.path}:{item.line} spelling {list(item.values)}")
        if problems:
            raise ScanError(f"capability {name} disagrees with the plan table: " + "; ".join(problems))
        ordered = [item for item, site in rows if site.ordered]
        derived[name] = {
            "members": list(members), "storedSpelling": list(spelling),
            "orderObservedAt": [f"{item.path}:{item.line}" for item in ordered],
            "sites": sorted({site.site for _, site in rows}),
        }
    return derived


def derive_surfaces(capabilities: dict) -> dict:
    surfaces = {}
    for surface, names in SURFACES.items():
        spelling: dict[str, str] = {}
        for name in names:
            for member, stored in zip(capabilities[name]["members"], capabilities[name]["storedSpelling"]):
                if spelling.setdefault(member, stored) != stored:
                    raise ScanError(f"surface {surface}: {member} stored as {spelling[member]} and {stored}")
        surfaces[surface] = {"capabilities": list(names), "storedSpelling": spelling}
    return surfaces


# Fixture commands of each surface (procedure_005). ``cli`` fixtures run the agent-braid command line;
# ``python`` fixtures print what a module surface writes or refuses for a host value.
_CONFIGURE = ["--scope", "project", "--source-root", "$ROOT/src", "--result-root", "$ROOT/res",
              "--executable", "$ROOT/bin/python"]
_LIGHTNING = (
    "import json\nfrom agent_braid import lightning_config as c\n"
    "print(json.dumps(c.defaults()['optimizer'], sort_keys=True))\n"
    "print(json.dumps(c.defaults()['rollout']['hosts']))\n"
    "for host in ('claude-code', 'claude', 'opencode', 'codex', 'bogus'):\n"
    "    value = c.defaults(); value['optimizer']['host'] = host\n"
    "    try:\n        c.validate(value); print(host, 'accepted')\n"
    "    except c.ConfigError as exc:\n        print(host, 'refused', exc.code, exc)\n"
)
_HOST_EVENTS = (
    "from agent_braid import tooling_host_events as e\n"
    "for host in ('codex', 'claude', 'claude-code', 'opencode', 'bogus'):\n"
    "    try:\n        e.parse_host_events(host, b'', version='1.0.0')\n        print(host, 'parsed')\n"
    "    except e.HostEventError as exc:\n        print(host, 'refused', exc)\n"
)
_MODULES = (
    "import json\n"
    "from agent_braid import harness_components as c, harness_hosts as h, harness_hooks as k, view_cli as v, view_loom as l\n"
    "from agent_braid import tooling_evaluation as te, tooling_human_audit as ta, lightning_schema as ls\n"
    "print(json.dumps({'harness_components.HOSTS': c.HOSTS, 'harness_components.GATED_HOSTS': c.GATED_HOSTS,\n"
    "    'harness_components.HOST_SUPPORT': c.HOST_SUPPORT, 'harness_hosts.GATED_HOSTS': h.GATED_HOSTS,\n"
    "    'harness_hooks._MODELED': sorted(k._MODELED), 'view_cli.HOSTS': v.HOSTS, 'view_loom.HOSTS': l.HOSTS,\n"
    "    'tooling_evaluation.HOSTS': te.HOSTS, 'tooling_human_audit.HOSTS': ta.HOSTS, 'lightning_schema.HOSTS': ls.HOSTS}))\n"
)
def _cli_fixtures(prefix: str, surface: str, accepted: tuple[str, ...], argv) -> list[dict]:
    """One fixture per host value; ``claude-code`` reuses the ``claude`` arguments and names it in ``aliasOf``."""
    rows = []
    for host in dict.fromkeys((*accepted, "claude-code", "opencode", "bogus")):
        same = "claude" if host == "claude-code" else host
        row = {"id": f"{prefix}-{host}", "surface": surface, "argparse": host not in accepted, "cli": argv(host, same)}
        if host == "claude-code" and "claude" in accepted:
            row["aliasOf"] = f"{prefix}-claude"
        rows.append(row)
    rows.append({"id": f"{prefix}-help", "surface": surface, "argparse": True, "cli": [*argv("x", "x")[:2], "--help"]})
    return rows


FIXTURES = (
    *_cli_fixtures("plugin-legacy", "plugin-assets", ("codex", "claude", "opencode"), lambda host, same: [
        "plugin", "legacy", "--host", host, "--home", "$ROOT/home", "--destination", f"$ROOT/legacy-{same}"]),
    *_cli_fixtures("tooling-configure", "plugin-assets", ("codex", "claude", "opencode"), lambda host, same: [
        "tooling", "configure", "--host", host, *_CONFIGURE, "--destination", f"$ROOT/dest-{same}"]),
    *_cli_fixtures("view-env", "viewer", ("claude", "codex"), lambda host, same: [
        "view", "env", "--host", host, "--port", "8765", "--runtime-dir", "$ROOT/view"]),
    {"id": "lightning-config-hosts", "surface": "lightning", "argparse": False, "python": _LIGHTNING},
    {"id": "host-events-hosts", "surface": "host-events", "argparse": False, "python": _HOST_EVENTS},
    {"id": "module-host-tables", "surface": "harness", "argparse": False, "python": _MODULES},
)
_CLI = "import sys\nsys.argv[0] = 'agent-braid'\nfrom agent_braid.cli import main\nsys.exit(main(sys.argv[1:]))\n"


def _normalize(raw: bytes, replacements: list[tuple[str, str]]) -> str:
    text = raw.decode("utf-8", errors="replace")
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def run_fixtures(fixture_root: Path, repository: Path = ROOT) -> list[dict]:
    if fixture_root.exists():
        shutil.rmtree(fixture_root)
    for name in ("src", "res", "bin", "home", "agent-braid-home"):
        (fixture_root / name).mkdir(parents=True)
    executable = fixture_root / "bin" / "python"
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o755)
    root = fixture_root.resolve()
    python = Path(sys.executable).resolve()
    replacements = [(str(root), "$ROOT"), (str(repository.resolve()), "$REPO"), (str(python), "$PYTHON"),
                     (sys.executable, "$PYTHON")]
    environment = {"PATH": os.defpath, "HOME": str(root / "home"), "AGENT_BRAID_HOME": str(root / "agent-braid-home"),
                   "PYTHONPATH": str(repository), "PYTHONHASHSEED": "0", "LC_ALL": "C.UTF-8", "COLUMNS": "100"}
    results = []
    for fixture in FIXTURES:
        if "cli" in fixture:
            command = [sys.executable, "-c", _CLI, *(part.replace("$ROOT", str(root)) for part in fixture["cli"])]
            shown = ["agent-braid", *fixture["cli"]]
        else:
            command = [sys.executable, "-c", fixture["python"]]
            shown = ["python", "-c", fixture["python"]]
        done = subprocess.run(command, cwd=root, env=environment, capture_output=True, timeout=120, check=False)
        record = {"id": fixture["id"], "surface": fixture["surface"], "command": shown, "exit": done.returncode,
                  "argparseText": fixture["argparse"], "aliasOf": fixture.get("aliasOf")}
        for stream, raw in (("stdout", done.stdout), ("stderr", done.stderr)):
            text = _normalize(raw, replacements)
            data = text.encode("utf-8")
            record[f"{stream}Sha256"] = hashlib.sha256(data).hexdigest()
            record[stream] = text if len(data) <= MAX_TEXT_BYTES else None
        results.append(record)
    shutil.rmtree(fixture_root)
    return results


def _collection_record(item: Collection, site: Site | None = None) -> dict:
    record = {"path": item.path, "line": item.line, "kind": item.kind, "context": item.context,
              "values": list(item.values)}
    if site is not None:
        record.update({"site": site.site, "capability": site.capability, "ordered": site.ordered})
    return record


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def _dirty(root: Path) -> bool:
    """Whether a scanned file or hosts.json differs from the commit; the owner modules are not scanned."""
    excluded = [f":(exclude){path}" for path in OWNERS]
    return bool(_git(root, "status", "--porcelain", "--", *SCAN_DIRECTORIES, HOSTS_JSON, *excluded))


def baseline(root: Path, fixture_root: Path) -> dict:
    collections = scan(root)
    result = classify(collections)
    if result["unclassified"]:
        raise ScanError("unclassified host collections: " + "; ".join(
            f"{item.path}:{item.line} {list(item.values)}" for item in result["unclassified"]))
    if result["missing"]:
        raise ScanError("plan sites not found: " + "; ".join(
            f"site {site.site} {site.path} {list(site.values)}" for site in result["missing"]))
    capabilities = derive_capabilities(result["sites"])
    hosts_json = (root / HOSTS_JSON).read_bytes()
    hosts_value = json.loads(hosts_json)["hosts"]
    if hosts_value != list(CAPABILITIES["plugin-assets"][1]):
        raise ScanError(f"{HOSTS_JSON} hosts {hosts_value} differ from the plugin-assets spelling")
    per_file = Counter(item.path for item in collections)
    return {
        "schema": SCHEMA,
        "commit": _git(root, "rev-parse", "HEAD"),
        "dirty": _dirty(root),
        "python": sys.version.split()[0],
        "scan": {"directories": list(SCAN_DIRECTORIES), "hostValues": sorted(HOST_VALUES),
                 "collections": len(collections), "files": len(per_file),
                 "siteCollections": len(result["sites"]), "exceptionCollections": len(result["exceptions"]),
                 "unclassified": 0},
        "sites": [_collection_record(item, site) for item, site in result["sites"]],
        "exceptions": {path: {"reason": reason, "collections": [_collection_record(item)
                                                                for item in result["exceptions"] if item.path == path]}
                       for path, reason in EXCEPTIONS.items()},
        "capabilities": capabilities,
        "surfaces": derive_surfaces(capabilities),
        "hostsJson": {"path": HOSTS_JSON, "sha256": hashlib.sha256(hosts_json).hexdigest(), "hosts": hosts_value},
        "fixtures": run_fixtures(fixture_root, root),
        "limits": [
            "Structural scan of literal collections in agent_braid/ and scripts/; dynamically built lists are not seen.",
            "Equality with this record shows preserved behavior at one commit, not that the memberships are right.",
            "Fixture digests computed over paths repeat only on the same machine and fixture root.",
            "No host was run; nothing here is qualification, observation or authorization.",
        ],
    }


def compare(before: dict, after: dict) -> dict:
    """Differences between two records, ignoring line numbers and contexts, which drift with unrelated edits.

    Two fixture changes are not differences. A fixture marked ``argparseText`` in both records whose exit
    status is unchanged may change its text (REQ-005: usage, help and invalid-choice text may also list
    ``claude-code``). A fixture with ``aliasOf`` that now produces exactly the earlier output of the fixture
    it names was accepted as the alias (REQ-004). Every other change is reported.
    """
    def sites(record):
        return Counter(json.dumps([row["site"], row["path"], row["kind"], row["values"], row["capability"]])
                       for row in record["sites"])

    def exceptions(record):
        return {path: Counter(json.dumps(row["values"]) for row in value["collections"])
                for path, value in record["exceptions"].items()}

    def capabilities(record):
        return {name: (row["members"], row["storedSpelling"]) for name, row in record["capabilities"].items()}

    fields = ("exit", "stdoutSha256", "stderrSha256")
    differences, exempt, aliases = [], [], []
    for name, read in (("sites", sites), ("exceptions", exceptions), ("capabilities", capabilities),
                       ("surfaces", lambda record: record["surfaces"]), ("hostsJson", lambda record: record["hostsJson"])):
        if read(before) != read(after):
            differences.append(name)
    old = {row["id"]: row for row in before["fixtures"]}
    new = {row["id"]: row for row in after["fixtures"]}
    for fixture in sorted(old.keys() | new.keys()):
        if fixture not in old or fixture not in new:
            differences.append(f"fixture {fixture}: present in one record only")
            continue
        changed = [field for field in fields if old[fixture][field] != new[fixture][field]]
        if not changed:
            continue
        alias = new[fixture].get("aliasOf")
        if alias and alias in old and all(new[fixture][field] == old[alias][field] for field in fields):
            aliases.append(f"fixture {fixture}: same output as {alias}")
        elif "exit" not in changed and old[fixture]["argparseText"] and new[fixture]["argparseText"]:
            exempt.append(f"fixture {fixture}: argparse text")
        else:
            differences.append(f"fixture {fixture}: {', '.join(changed)}")
    return {"before": before["commit"], "after": after["commit"], "identical": not differences,
            "differences": differences, "argparseExempt": exempt, "aliasAccepted": aliases}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="classify every host collection; exit 1 when one is unclassified")
    check.add_argument("--root", type=Path, default=ROOT)
    record = commands.add_parser("baseline", help="write the differential baseline record")
    record.add_argument("--root", type=Path, default=ROOT)
    record.add_argument("--output", type=Path, required=True)
    record.add_argument("--fixture-root", type=Path,
                        default=Path(tempfile.gettempdir()).resolve() / "agent-braid-host-scan")
    record.add_argument("--compare", type=Path, help="embed the comparison with this earlier record")
    diff = commands.add_parser("compare", help="compare two baseline records; exit 1 on a non-exempt difference")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    if args.command == "compare":
        result = compare(*(json.loads(path.read_text(encoding="utf-8")) for path in (args.before, args.after)))
        print(json.dumps(result, indent=2))
        return 0 if result["identical"] else 1
    if args.command == "check":
        result = classify(scan(args.root))
        for item in result["unclassified"]:
            print(f"unclassified: {item.path}:{item.line} {item.kind} {item.context} {list(item.values)}")
        for site in result["missing"]:
            print(f"replaced or missing: site {site.site} {site.path} {list(site.values)}")
        print(f"{len(result['sites'])} site, {len(result['exceptions'])} exception, "
              f"{len(result['unclassified'])} unclassified collections")
        return 1 if result["unclassified"] else 0
    try:
        value = baseline(args.root, args.fixture_root)
        if args.compare:
            value["comparison"] = compare(json.loads(args.compare.read_text(encoding="utf-8")), value)
    except ScanError as exc:
        print(f"host scan failed: {exc}", file=sys.stderr)
        return 1
    args.output.write_text(json.dumps(value, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"wrote {args.output}: {value['scan']['collections']} collections, {len(value['fixtures'])} fixtures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
