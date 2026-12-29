# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 host scan: find literal host collections and record the differential baseline.

The scan walks every ``*.py`` file under ``agent_braid/`` and ``scripts/`` and reports each tuple, list,
set and dictionary (by its keys) whose direct elements hold two or more host identifiers (``codex``,
``claude``, ``claude-code``, ``opencode``) as string constants. Each collection is classified against
the plan of SPEC-087 (``specs/087-host-registry/plan.md``): a numbered plan site, matched on its path,
kind, host values and every other element, or one of the ten exception files with its recorded reason.
A collection that is neither is unclassified and fails the scan, so a site that gains any element,
including a new host name, stops matching. T002 records the baseline with it; T007 reuses it.

    python3 scripts/host_scan.py check            # exit 1 when a collection is unclassified
    python3 scripts/host_scan.py baseline --output specs/087-host-registry/evidence/t002-baseline.json
    python3 scripts/host_scan.py compare BEFORE.json AFTER.json   # exit 1 on a difference

``baseline`` derives every capability's members, order and stored spelling from the classified sites
and fails when they disagree with the plan's membership table. It records the SHA-256 of the packaged
``hosts.json`` and the outputs of the fixture commands of each surface, and refuses a tree whose scanned
files differ from the commit. ``--compare`` embeds a comparison with an earlier record and exits 1 when
they differ.

Host constants outside that definition (in dictionary values, or one level down in nested tuples and
lists) are listed as ``outsideDefinition`` for review; they do not fail the scan, because the plan's
count of 63 collections uses the definition above.

Fixture commands run under a fixed root (``--fixture-root``, default ``<tempdir>/agent-braid-host-scan``,
outside the repository) with ``HOME`` and ``AGENT_BRAID_HOME`` inside it, so their bytes repeat on the
same machine. Paths are recorded with the root, repository and interpreter replaced by ``$ROOT``,
``$REPO`` and ``$PYTHON``; digests the commands compute over paths repeat only with the same root,
platform and Python, which ``compare`` checks. The scan is structural: it does not observe that any
host works, and a host list built dynamically is not seen.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Iterable

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRECTORIES = ("agent_braid", "scripts")
REGISTRY = "agent_braid/host_registry.py"
HOST_VALUES = frozenset({"codex", "claude", "claude-code", "opencode"})
ALIASES = {"claude": "claude-code"}
HOSTS_JSON = "integrations/agent-braid/hosts.json"
SCHEMA = "agent-braid-host-scan-baseline/v1"
MAX_TEXT_BYTES = 16 * 1024
OUTPUT_FIELDS = ("exit", "stdoutSha256", "stderrSha256")
DEFINITION_FIELDS = ("group", "surface", "command", "argparseText", "aliasOf")
ROOT_MARKER = ".agent-braid-host-scan"
FIXTURE_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Collection:
    """One literal collection with two or more host identifiers; ``extra`` holds its other elements."""

    path: str
    line: int
    kind: str
    context: str
    values: tuple[str, ...]
    extra: tuple[str, ...] = ()

    @property
    def key(self) -> tuple:
        return (self.path, self.kind, self.values, self.extra)


@dataclass(frozen=True)
class Site:
    """One expected collection of a numbered plan site; ``ordered`` when its order is observable."""

    site: int
    path: str
    kind: str
    values: tuple[str, ...]
    capability: str
    ordered: bool
    extra: tuple[str, ...] = ()

    @property
    def key(self) -> tuple:
        return (self.path, self.kind, self.values, self.extra)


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
    Site(26, "agent_braid/view_loom.py", "tuple", ("claude", "codex"), "viewer-hosts", True, ("'braid'", "'other'")),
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
    # Owner decision of 2026-12-01 (extends OD-5 of 2026-11-27): measurement driver; migrates to the registry later.
    "scripts/spec080_heldout_runs.py": "SPEC-080 held-out measurement driver, like the SPEC-069 drivers; migrates to the registry later.",
    # Delegated decision, SPEC-080 evidence/delegated-decisions-20261222.md, S080-D1 and S080-D2 (caps and routes per host).
    "scripts/spec080_cycle2.py": "SPEC-080 cycle 2 driver, like the held-out driver; migrates to the registry later.",
    # Decision of the tech lead agent, SPEC-089 evidence/t001-amendment-20261229.md, point 15. It takes the hosts themselves from the scorer.
    "scripts/beta_measurement.py": "SPEC-089 measurement driver: facts of each host at one pinned version, frozen with the measurement by the hash of the file.",
    "scripts/spec_kit.py": _SPEC_KIT,
    "scripts/test_spec_kit_integration.py": _SPEC_KIT,
    "scripts/validate_spec_kit.py": _SPEC_KIT,
    "scripts/validate_m0_closure.py": _SPEC_KIT,
}

# The two modules that own host lists by definition: the registry (T003) and this scan's own record of
# the plan. Their collections are not scanned.
OWNERS = {
    REGISTRY: "The host registry (SPEC-087 T003): the one place that names the hosts.",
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
assert {site.capability for site in SITES} <= CAPABILITIES.keys(), "a site names an unknown capability"


class ScanError(Exception):
    """The tree or the baseline disagrees with the plan."""


def canonical(value: str) -> str:
    return ALIASES.get(value, value)


def _context(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    """Name the nearest assignment target or call keyword, and the function or class, around a node."""
    label = None
    current = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return f"{parent.name}:{label}" if label else parent.name
        if label is None:
            if isinstance(parent, ast.keyword) and parent.arg:
                label = parent.arg
            elif isinstance(parent, ast.Assign):
                label = ",".join(ast.unparse(target) for target in parent.targets)
            elif isinstance(parent, ast.AnnAssign):
                label = ast.unparse(parent.target)
        current = parent
    return label or "<module>"


def _is_host(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value in HOST_VALUES


def _elements(node: ast.AST) -> list[ast.AST] | None:
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return node.elts
    if isinstance(node, ast.Dict):
        return [key if key is not None else ast.Starred(value) for key, value in zip(node.keys, node.values)]
    return None


def _wider_hosts(node: ast.AST, elements: list[ast.AST]) -> list[str]:
    """Host constants in dictionary values and one level down in nested tuples and lists."""
    found = [value.value for value in getattr(node, "values", []) if _is_host(value)]
    for element in elements:
        if isinstance(element, (ast.Tuple, ast.List)):
            found += [inner.value for inner in element.elts if _is_host(inner)]
    return found


def scan_source(source: str, path: str) -> tuple[list[Collection], list[Collection]]:
    """The collections of the definition, and the host-bearing collections outside it."""
    tree = ast.parse(source, filename=path)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    found, outside = [], []
    for node in ast.walk(tree):
        elements = _elements(node)
        if elements is None:
            continue
        kind = type(node).__name__.lower()
        values = tuple(element.value for element in elements if _is_host(element))
        if len(values) >= 2:
            extra = tuple(ast.unparse(element) for element in elements if not _is_host(element))
            found.append(Collection(path, node.lineno, kind, _context(node, parents), values, extra))
        else:
            wider = values + tuple(_wider_hosts(node, elements))
            if len(wider) >= 2:
                outside.append(Collection(path, node.lineno, kind, _context(node, parents), wider))
    order = lambda item: (item.line, item.kind, item.values)  # noqa: E731
    return sorted(found, key=order), sorted(outside, key=order)


def _files(root: Path) -> Iterable[tuple[str, Path]]:
    for directory in SCAN_DIRECTORIES:
        for file in sorted((root / directory).rglob("*.py")):
            relative = file.relative_to(root).as_posix()
            if relative not in OWNERS:
                yield relative, file


def scan(root: Path = ROOT) -> list[Collection]:
    return [item for relative, file in _files(root)
            for item in scan_source(file.read_text(encoding="utf-8"), relative)[0]]


def scan_outside(root: Path = ROOT) -> list[Collection]:
    """Host-bearing collections outside the definition, in files that are not exceptions."""
    return [item for relative, file in _files(root) if relative not in EXCEPTIONS
            for item in scan_source(file.read_text(encoding="utf-8"), relative)[1]]


def classify(collections: Iterable[Collection], sites: tuple[Site, ...] = SITES,
             exceptions: dict[str, str] = EXCEPTIONS) -> dict:
    """Match each collection to an unused plan site with the same key, or to an exception file."""
    remaining = list(sites)
    matched: list[tuple[Collection, Site]] = []
    excepted: list[Collection] = []
    unclassified: list[Collection] = []
    for item in collections:
        if item.path in exceptions:
            excepted.append(item)
            continue
        site = next((site for site in remaining if site.key == item.key), None)
        if site is None:
            unclassified.append(item)
        else:
            remaining.remove(site)
            matched.append((item, site))
    return {"sites": matched, "exceptions": excepted, "unclassified": unclassified, "missing": remaining}


def derive_capabilities(matched: list[tuple[Collection, Site]], registry=None,
                        from_registry: frozenset[str] = frozenset()) -> dict:
    """Members, order and stored spelling of each capability as observed at its sites, checked against the table.

    A capability named in ``from_registry`` (every one of its plan sites replaced by a registry query) has no
    literal site left; its members and spelling are read from ``registry`` (the scanned tree's
    ``host_registry`` module) and checked against the table instead.
    """
    derived = {}
    for name, (members, spelling) in CAPABILITIES.items():
        rows = [(item, site) for item, site in matched if site.capability == name]
        if not rows and name in from_registry and registry is not None:
            answer = (tuple(registry.hosts_with(name)), tuple(registry.stored(name)))
            if answer != (members, spelling):
                raise ScanError(f"capability {name}: the registry answers {answer}, not the plan table")
            derived[name] = {"members": list(members), "storedSpelling": list(spelling),
                             "orderObservedAt": [REGISTRY], "sites": []}
            continue
        if not rows:
            raise ScanError(f"capability {name}: no site found")
        expected = dict(zip(members, spelling))
        problems = []
        observed_spelling: dict[str, str] = {}
        for item, site in rows:
            canon = tuple(canonical(value) for value in item.values)
            if Counter(canon) != Counter(members):
                problems.append(f"{item.path}:{item.line} members {list(item.values)}")
            elif site.ordered and canon != members:
                problems.append(f"{item.path}:{item.line} order {list(item.values)}")
            elif any(expected[canonical(value)] != value for value in item.values):
                problems.append(f"{item.path}:{item.line} spelling {list(item.values)}")
            else:
                observed_spelling.update((canonical(value), value) for value in item.values)
        if problems:
            raise ScanError(f"capability {name} disagrees with the plan table: " + "; ".join(problems))
        ordered = [item for item, site in rows if site.ordered]
        observed = tuple(canonical(value) for value in ordered[0].values) if ordered else members
        derived[name] = {
            "members": list(observed), "storedSpelling": [observed_spelling[member] for member in observed],
            "orderObservedAt": [f"{item.path}:{item.line}" for item in ordered],
            "sites": sorted({site.site for _, site in rows}),
        }
    return derived


def load_registry(root: Path):
    """The ``host_registry`` module of the tree at ``root`` (standard library only; it reads nothing)."""
    name = "_host_scan_registry"
    spec = importlib.util.spec_from_file_location(name, root / REGISTRY)
    if spec is None or spec.loader is None:
        raise ScanError(f"{root / REGISTRY}: cannot load the host registry")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve the module's annotations through sys.modules
    try:
        spec.loader.exec_module(module)
    except (OSError, SyntaxError) as exc:
        raise ScanError(f"{root / REGISTRY}: cannot load the host registry: {exc}") from None
    finally:
        sys.modules.pop(name, None)
    return module


def fully_replaced(replaced: Iterable[str]) -> frozenset[str]:
    """The capabilities every plan site collection of which a ``replaced`` token names."""
    tokens = tuple(replaced)
    return frozenset(name for name in CAPABILITIES
                     if all(_is_replaced(tokens, site.site, site.kind) for site in SITES if site.capability == name))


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
# ``python`` fixtures print what a module surface accepts, refuses or holds for a host value. A fixture
# whose input is the other spelling of Claude Code names, in ``aliasOf``, the fixture whose output it must
# reproduce once the input is normalized (REQ-004).
_CONFIGURE = ["--scope", "project", "--source-root", "$ROOT/src", "--result-root", "$ROOT/res",
              "--executable", "$ROOT/bin/python"]
_LIGHTNING = (
    "from agent_braid import lightning_config as c\n"
    "value = c.defaults(); value['optimizer']['host'] = {host!r}\n"
    "try:\n    c.validate(value); print('optimizer', {host!r}, 'accepted')\n"
    "except c.ConfigError as exc:\n    print('optimizer', {host!r}, 'refused', exc.code, exc)\n"
    "value = c.defaults(); value['rollout']['hosts'] = [{host!r}]\n"
    "try:\n    c.validate(value); print('rollout', {host!r}, 'accepted')\n"
    "except c.ConfigError as exc:\n    print('rollout', {host!r}, 'refused', exc.code, exc)\n"
)
_HOST_EVENTS = (
    "from agent_braid import tooling_host_events as e\n"
    "for host in ('codex', 'claude', 'claude-code', 'opencode', 'bogus'):\n"
    "    try:\n        e.parse_host_events(host, b'', version='1.0.0')\n        print(host, 'parsed')\n"
    "    except e.HostEventError as exc:\n        print(host, 'refused', exc)\n"
)
_TABLES = (
    "import json\nfrom agent_braid import {modules}\n"
    "def keys(value):\n    return sorted(value) if isinstance(value, (set, frozenset)) else list(value)\n"
    "print(json.dumps({{name: keys(eval(name)) for name in {names!r}}}, indent=1))\n"
)


def _tables(fixture: str, surface: str, names: tuple[str, ...]) -> dict:
    modules = ", ".join(sorted({name.split(".")[0] for name in names}))
    return {"id": fixture, "surface": surface, "argparse": False,
            "python": _TABLES.format(modules=modules, names=names)}


def _host_fixtures(prefix: str, surface: str, accepted: tuple[str, ...], build: Callable[[str, str], dict]) -> list[dict]:
    """One fixture per host value: the accepted ones, the other Claude spelling, the unsupported ones, bogus.

    ``build(value, shared)`` returns the fixture body; ``shared`` is the accepted Claude spelling for the
    alias input, so both fixtures use the same paths.
    """
    claude = next(value for value in accepted if canonical(value) == "claude-code") if any(
        canonical(value) == "claude-code" for value in accepted) else None
    alias = {"claude": "claude-code", "claude-code": "claude"}.get(claude, "claude")
    rows = []
    for value in dict.fromkeys((*accepted, alias, "claude", "claude-code", "codex", "opencode", "bogus")):
        row = {"id": f"{prefix}-{value}", "group": prefix, "surface": surface, **build(value, claude if value == alias and claude else value)}
        if value == alias and claude:
            row["aliasOf"] = f"{prefix}-{claude}"
        rows.append(row)
    return rows


def _cli(command: tuple[str, ...], options: Callable[[str], list[str]], accepted: tuple[str, ...]):
    return lambda value, shared: {"argparse": value not in accepted,
                                  "cli": [*command, "--host", value, *options(shared)]}


def _cli_fixtures(prefix: str, surface: str, accepted: tuple[str, ...], command: tuple[str, ...],
                  options: Callable[[str], list[str]]) -> list[dict]:
    return [*_host_fixtures(prefix, surface, accepted, _cli(command, options, accepted)),
            {"id": f"{prefix}-help", "group": prefix, "surface": surface, "argparse": True, "cli": [*command, "--help"]}]


_PLUGIN_ACCEPTED = ("codex", "claude", "opencode")
FIXTURES = (
    *_cli_fixtures("plugin-legacy", "plugin-assets", _PLUGIN_ACCEPTED, ("plugin", "legacy"),
                   lambda shared: ["--home", "$ROOT/home", "--destination", f"$ROOT/legacy-{shared}"]),
    *_cli_fixtures("tooling-configure", "plugin-assets", _PLUGIN_ACCEPTED, ("tooling", "configure"),
                   lambda shared: [*_CONFIGURE, "--destination", f"$ROOT/dest-{shared}"]),
    *_cli_fixtures("view-env", "viewer", ("claude", "codex"), ("view", "env"),
                   lambda shared: ["--port", "8765", "--runtime-dir", "$ROOT/view"]),
    *_host_fixtures("lightning-config", "lightning", ("claude-code", "opencode"),
                    lambda value, shared: {"argparse": False, "python": _LIGHTNING.format(host=value)}),
    {"id": "host-events-hosts", "surface": "host-events", "argparse": False, "python": _HOST_EVENTS},
    _tables("tooling-measurement-tables", "tooling", (
        "tooling_hosts._SUPPORTED_HOSTS", "tooling_evaluation.HOSTS", "tooling_human_audit.HOSTS",
        "tooling_subscription._AUTH", "tooling_subscription_estimate._HOSTS", "tooling_interface_observer._ORIGINS")),
    _tables("lightning-tables", "lightning", (
        "lightning_config.HOSTS", "lightning_schema.HOSTS", "lightning_runner.CREDENTIALS",
        "lightning_hosts.META_TOOLS", "lightning_hosts.PARSERS")),
    _tables("harness-tables", "harness", (
        "harness_components.HOSTS", "harness_components.GATED_HOSTS", "harness_components.HOST_SUPPORT",
        "harness_hosts.GATED_HOSTS", "harness_hooks._MODELED")),
    _tables("viewer-tables", "viewer", ("view_cli.HOSTS", "view_loom.HOSTS")),
)
assert len({fixture["id"] for fixture in FIXTURES}) == len(FIXTURES), "duplicate fixture id"
_CLI = "import sys\nsys.argv[0] = 'agent-braid'\nfrom agent_braid.cli import main\nsys.exit(main(sys.argv[1:]))\n"


def _normalize(raw: bytes, replacements: list[tuple[str, str]]) -> str:
    text = raw.decode("utf-8", errors="backslashreplace")
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def _prepare_root(fixture_root: Path, repository: Path) -> Path:
    """Create the fixture root, or reuse one this script created; refuse any other existing path."""
    root = fixture_root.resolve()
    if root == repository.resolve() or repository.resolve() in root.parents or root in repository.resolve().parents:
        raise ScanError(f"fixture root {root} overlaps the repository")
    if root.exists():
        if not (root / ROOT_MARKER).is_file():
            raise ScanError(f"fixture root {root} exists and was not created by host_scan; choose another path")
        shutil.rmtree(root)
    root.mkdir(parents=True)
    (root / ROOT_MARKER).write_text("created by scripts/host_scan.py\n", encoding="utf-8")
    for name in ("src", "res", "bin", "home", "agent-braid-home"):
        (root / name).mkdir()
    executable = root / "bin" / "python"
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o755)
    return root


def run_fixtures(fixture_root: Path, repository: Path = ROOT) -> list[dict]:
    root = _prepare_root(fixture_root, repository)
    python = Path(sys.executable).resolve()
    replacements = sorted({(str(root), "$ROOT"), (str(repository.resolve()), "$REPO"), (str(python), "$PYTHON"),
                           (sys.executable, "$PYTHON")}, key=lambda pair: -len(pair[0]))
    environment = {"PATH": os.defpath, "HOME": str(root / "home"), "AGENT_BRAID_HOME": str(root / "agent-braid-home"),
                   "PYTHONPATH": str(repository), "PYTHONHASHSEED": "0", "LC_ALL": "C.UTF-8", "COLUMNS": "100"}
    results = []
    try:
        for fixture in FIXTURES:
            if "cli" in fixture:
                command = [sys.executable, "-c", _CLI, *(part.replace("$ROOT", str(root)) for part in fixture["cli"])]
                shown = ["agent-braid", *fixture["cli"]]
            else:
                command = [sys.executable, "-c", fixture["python"]]
                shown = ["python", "-c", fixture["python"]]
            try:
                done = subprocess.run(command, cwd=root, env=environment, capture_output=True,
                                      timeout=FIXTURE_TIMEOUT_SECONDS, check=False)
            except subprocess.TimeoutExpired as exc:
                raise ScanError(f"fixture {fixture['id']} timed out") from exc
            record = {"id": fixture["id"], "surface": fixture["surface"], "command": shown, "exit": done.returncode,
                      "group": fixture.get("group"), "argparseText": fixture["argparse"],
                      "aliasOf": fixture.get("aliasOf")}
            for stream, raw in (("stdout", done.stdout), ("stderr", done.stderr)):
                text = _normalize(raw, replacements)
                data = text.encode("utf-8")
                record[f"{stream}Sha256"] = hashlib.sha256(data).hexdigest()
                record[stream] = text if len(data) <= MAX_TEXT_BYTES else None
            if done.returncode not in ((0, 2) if "cli" in fixture else (0,)) or b"Traceback" in done.stderr + done.stdout:
                raise ScanError(f"fixture {fixture['id']} failed unexpectedly (exit {done.returncode}): "
                                f"{record['stderr'] or ''}"[-2000:])
            results.append(record)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return results


def _collection_record(item: Collection, site: Site | None = None) -> dict:
    record = {"path": item.path, "line": item.line, "kind": item.kind, "context": item.context,
              "values": list(item.values)}
    if item.extra:
        record["extra"] = list(item.extra)
    if site is not None:
        record.update({"site": site.site, "capability": site.capability, "ordered": site.ordered})
    return record


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if done.returncode:
        raise ScanError(f"git {' '.join(args)} failed in {root}: {done.stderr.strip()}")
    return done.stdout.strip()


def _dirty(root: Path) -> bool:
    """Whether a scanned file or hosts.json differs from the commit; the owner modules are not scanned."""
    excluded = [f":(exclude){path}" for path in OWNERS]
    return bool(_git(root, "status", "--porcelain", "--", *SCAN_DIRECTORIES, HOSTS_JSON, *excluded))


_TOKEN = re.compile(r"^([1-9][0-9]*)(?::(tuple|list|set|dict))?$")


def _replaced(token: str, site: int, kind: str) -> bool:
    """Whether a ``--replaced`` token (``N`` or ``N:kind``) names a collection of a site."""
    match = _TOKEN.match(token)
    if match is None:
        raise ScanError(f"replaced token {token!r} is not N or N:kind")
    return int(match.group(1)) == site and match.group(2) in (None, kind)


def _is_replaced(tokens: Iterable[str], site: int, kind: str) -> bool:
    return any(_replaced(token, site, kind) for token in tokens)


def baseline(root: Path, fixture_root: Path, replaced: frozenset[str] = frozenset()) -> dict:
    """The record of ``root``; ``replaced`` names (``N`` or ``N:kind``) the plan site collections a later
    task replaced with registry queries."""
    if _dirty(root):
        raise ScanError(f"{root}: scanned files differ from the commit; record from a clean tree")
    collections = scan(root)
    result = classify(collections)
    if result["unclassified"]:
        raise ScanError("unclassified host collections: " + "; ".join(
            f"{item.path}:{item.line} {list(item.values)} {list(item.extra)}" for item in result["unclassified"]))
    unexpected = [site for site in result["missing"] if not _is_replaced(replaced, site.site, site.kind)]
    if unexpected:
        raise ScanError("plan sites not found: " + "; ".join(
            f"site {site.site} {site.path} {list(site.values)}" for site in unexpected))
    # Every collection a token names must be missing: "4" also names site 4's dict, which stays literal.
    still = sorted(token for token in replaced
                   if any(_replaced(token, site.site, site.kind) for _, site in result["sites"])
                   or not any(_replaced(token, site.site, site.kind) for site in result["missing"]))
    if still:
        raise ScanError(f"collections named as replaced are still literal or unknown: {still}")
    from_registry = fully_replaced(replaced)
    capabilities = derive_capabilities(result["sites"], load_registry(root) if from_registry else None, from_registry)
    hosts_json = (root / HOSTS_JSON).read_bytes()
    hosts_value = json.loads(hosts_json)["hosts"]
    if hosts_value != capabilities["plugin-assets"]["storedSpelling"]:
        raise ScanError(f"{HOSTS_JSON} hosts {hosts_value} differ from the plugin-assets spelling")
    by_path = defaultdict(list)
    for item in result["exceptions"]:
        by_path[item.path].append(_collection_record(item))
    return {
        "schema": SCHEMA,
        "commit": _git(root, "rev-parse", "HEAD"),
        "dirty": False,
        "scanSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "environment": {"python": platform.python_version(), "platform": f"{sys.platform}-{platform.machine()}",
                        "fixtureRoot": str(fixture_root.resolve())},
        "scan": {"directories": list(SCAN_DIRECTORIES), "hostValues": sorted(HOST_VALUES),
                 "collections": len(collections), "files": len({item.path for item in collections}),
                 "siteCollections": len(result["sites"]), "exceptionCollections": len(result["exceptions"]),
                 "unclassified": 0},
        "sites": [_collection_record(item, site) for item, site in result["sites"]],
        "replacedSites": sorted(replaced),
        "exceptions": {path: {"reason": reason, "collections": by_path[path]} for path, reason in EXCEPTIONS.items()},
        "outsideDefinition": [_collection_record(item) for item in scan_outside(root)],
        "capabilities": capabilities,
        "surfaces": derive_surfaces(capabilities),
        "hostsJson": {"path": HOSTS_JSON, "sha256": hashlib.sha256(hosts_json).hexdigest(), "hosts": hosts_value},
        "fixtures": run_fixtures(fixture_root, root),
        "limits": [
            "Structural scan of literal collections in agent_braid/ and scripts/; dynamically built lists are not seen.",
            "outsideDefinition lists host constants in dictionary values and nested pairs for review; they do not fail.",
            "Equality with this record shows preserved behavior at one commit, not that the memberships are right.",
            "Fixture digests computed over paths repeat only with the same platform, Python and fixture root.",
            "No host was run; nothing here is qualification, observation or authorization.",
        ],
    }


def _sites_key(record: dict) -> Counter:
    return Counter(json.dumps([row["site"], row["path"], row["kind"], row["values"], row.get("extra", []),
                               row["capability"]]) for row in record["sites"])


def _exceptions_key(record: dict) -> dict:
    return {path: Counter(json.dumps(row["values"]) for row in value["collections"])
            for path, value in record["exceptions"].items()}


def _capabilities_key(record: dict) -> dict:
    return {name: (row["members"], row["storedSpelling"]) for name, row in record["capabilities"].items()}


_PROJECTIONS = {"environment": lambda record: record["environment"], "sites": _sites_key,
                "exceptions": _exceptions_key, "capabilities": _capabilities_key,
                "surfaces": lambda record: record["surfaces"], "hostsJson": lambda record: record["hostsJson"]}


def _same_output(left: dict, right: dict) -> bool:
    return all(left[field] == right[field] for field in OUTPUT_FIELDS)


def compare(before: dict, after: dict) -> dict:
    """Differences between two records, ignoring line numbers and contexts, which drift with unrelated edits.

    The environment (Python, platform, fixture root) must match, since fixture digests depend on it. Three
    fixture changes are not differences:

    - ``argparseExempt``: a fixture marked ``argparseText`` in both records keeps its exit status, and only
      the stream argparse writes changes (stderr for a refusal, stdout for help). REQ-005 lets usage, help
      and invalid-choice text also list ``claude-code``.
    - ``aliasAccepted``: a fixture with ``aliasOf`` now produces exactly the earlier output of the fixture
      it names, the canonical spelling of the same input (REQ-004).
    - ``aliasIndistinct``: as ``aliasAccepted``, but the named fixture's earlier output equals that of
      another host value of the same command, so the fixture cannot tell which host was selected.

    Sites the later record lists in ``replacedSites`` (replaced on purpose by a registry query) are left
    out of the earlier record's sites. Every other change, including a changed fixture definition, is
    reported.
    """
    replaced = set(after.get("replacedSites", [])) - set(before.get("replacedSites", []))
    before = {**before, "sites": [row for row in before["sites"] if not _is_replaced(replaced, row["site"], row["kind"])]}
    differences = [name for name, read in _PROJECTIONS.items() if read(before) != read(after)]
    exempt, aliases, indistinct = [], [], []
    old = {row["id"]: row for row in before["fixtures"]}
    new = {row["id"]: row for row in after["fixtures"]}
    for fixture in sorted(old.keys() | new.keys()):
        if fixture not in old or fixture not in new:
            differences.append(f"fixture {fixture}: present in one record only")
            continue
        was, now = old[fixture], new[fixture]
        if any(was.get(field) != now.get(field) for field in DEFINITION_FIELDS):
            differences.append(f"fixture {fixture}: definition changed")
            continue
        changed = [field for field in OUTPUT_FIELDS if was[field] != now[field]]
        if not changed:
            continue
        alias = now.get("aliasOf")
        if alias in old and _same_output(now, old[alias]):
            twins = [row["id"] for row in before["fixtures"] if row["id"] not in (alias, fixture)
                     and row.get("group") == was.get("group") and _same_output(row, old[alias])]
            (indistinct if twins else aliases).append(f"fixture {fixture}: same output as {alias}"
                                                      + (f" (also {', '.join(twins)})" if twins else ""))
        elif was["argparseText"] and changed == [("stdoutSha256" if was["exit"] == 0 else "stderrSha256")]:
            exempt.append(f"fixture {fixture}: argparse text")
        else:
            differences.append(f"fixture {fixture}: {', '.join(changed)}")
    return {"before": before["commit"], "after": after["commit"], "identical": not differences,
            "differences": differences, "argparseExempt": exempt, "aliasAccepted": aliases,
            "aliasIndistinct": indistinct}


def _check(args) -> int:
    result = classify(scan(args.root))
    for item in result["unclassified"]:
        print(f"unclassified: {item.path}:{item.line} {item.kind} {item.context} {list(item.values)} {list(item.extra)}")
    for site in result["missing"]:
        print(f"replaced or missing: site {site.site} {site.path} {list(site.values)}")
    print(f"{len(result['sites'])} site, {len(result['exceptions'])} exception, "
          f"{len(result['unclassified'])} unclassified collections; "
          f"{len(scan_outside(args.root))} outside the definition (listed by baseline)")
    return 1 if result["unclassified"] else 0


def _compare(args) -> int:
    result = compare(*(json.loads(path.read_text(encoding="utf-8")) for path in (args.before, args.after)))
    print(json.dumps(result, indent=2))
    return 0 if result["identical"] else 1


def _baseline(args) -> int:
    try:
        value = baseline(args.root, args.fixture_root, frozenset(args.replaced))
    except ScanError as exc:
        print(f"host scan failed: {exc}", file=sys.stderr)
        return 1
    if args.compare:
        value["comparison"] = compare(json.loads(args.compare.read_text(encoding="utf-8")), value)
    args.output.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output}: {value['scan']['collections']} collections, {len(value['fixtures'])} fixtures")
    if args.compare and not value["comparison"]["identical"]:
        print(f"differences from {args.compare}: {value['comparison']['differences']}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check_parser = commands.add_parser("check", help="classify every host collection; exit 1 when one is unclassified")
    check_parser.add_argument("--root", type=Path, default=ROOT)
    check_parser.set_defaults(run=_check)
    baseline_parser = commands.add_parser("baseline", help="write the differential baseline record")
    baseline_parser.add_argument("--root", type=Path, default=ROOT)
    baseline_parser.add_argument("--output", type=Path, required=True)
    baseline_parser.add_argument("--fixture-root", type=Path,
                                 default=Path(tempfile.gettempdir()).resolve() / "agent-braid-host-scan")
    baseline_parser.add_argument("--compare", type=Path, help="embed the comparison with this earlier record")
    baseline_parser.add_argument("--replaced", nargs="*", default=[],
                                 help="plan site collections (N or N:kind) replaced with registry queries (T006/T010)")
    baseline_parser.set_defaults(run=_baseline)
    compare_parser = commands.add_parser("compare", help="compare two baseline records; exit 1 on a difference")
    compare_parser.add_argument("before", type=Path)
    compare_parser.add_argument("after", type=Path)
    compare_parser.set_defaults(run=_compare)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
