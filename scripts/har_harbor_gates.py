#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T003 (REQ-003 / SC-003, procedure_003): the runtime and pinning gate.

Checks, in order: the pins below are complete (exact versions, artifact digests,
images by digest, no floating tag or placeholder); a job config validated against
them; the Docker Desktop runtime (OD-2) at its pinned client, server and platform
version; Harbor installed into a fresh isolated virtual environment only from the
pinned wheel whose SHA-256 matches; every pinned image pulled by digest and confirmed
by the runtime. A failed or unreadable check fails the gate, later checks are marked
not run, and the record says T007 closes infeasible (OD-6) with T006, T005 and T004
not run.

The default is a dry run: it runs no command other than a local `git rev-parse HEAD`,
needs no network, and writes the
``planned`` record with the owner's command. Only the owner runs ``--run`` (decision 7
of docs/development/FOUNDER_DECISIONS_20261130.md); it installs Harbor into ``--venv``
(a new directory outside this repository) and pulls the pinned images. It runs no
container, no job and no agent, and uses no credential and no quota.

    python3 scripts/har_harbor_gates.py                       # dry run, planned record
    python3 scripts/har_harbor_gates.py --run --python PY --venv DIR

T006 (network), T005 (cost) and T004 (credential) follow in that order (OQ-1) with
``--gate``. Each dry run checks its inputs offline and writes the frozen run plan (the exact
owner command, its preconditions and what it writes) as a ``planned`` record:

    python3 scripts/har_harbor_gates.py --gate T006            # also T005, T004
    python3 scripts/har_harbor_gates.py --gate T006 --run --harbor HARBOR --work DIR
    python3 scripts/har_harbor_gates.py --gate T005 --run --readings FILE

T006 runs one Harbor probe job (no model, no credential) in the verified claude-code image
(scripts/docker/harbor-claude-code). T005 checks owner-typed quota readings; it reads no quota.
T004 ``--run`` refuses until the owner decisions it is blocked on are recorded. Under OD-3 (a)
(owner, Q7, 2026-12-02) its credential path is the host-side proxy in
scripts/harbor_t004/credential_proxy.py, whose bounds and source hash are part of the T004 config.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from typing import Callable, List, Optional

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "specs/084-harbor-evaluation-substrate/evidence/t003-runtime-pinning.json"
FORMAT = "braid-harbor-gate/v0.1"
PLACEHOLDER = "UNPINNED"
OUT_OF_SCOPE = "out-of-scope"
OD5_REASON = "OD-5 later host"
TIMEOUT_SECONDS = 1800

# Pins. Sources: runtime read from the local `docker version` on 2026-12-01 (OD-2,
# Docker Desktop already installed; server linux/arm64); Harbor from
# https://pypi.org/pypi/harbor/0.27.0/json read on 2026-12-01; adapter install routes from
# the Harbor v0.27.0 sources (src/harbor/agents/installed/*.py). Owner decision of
# 2026-12-01 (evidence/owner-decisions-20261201.md): only claude-code and the base image
# are pinned; the other adapters are out of scope until their OD-5 turn and a job config
# naming them is refused. claude-code: version and the linux-arm64 binary checksum from its
# release manifest (read 2026-12-01), the linux-x64 checksum kept as the alternative; its
# bootstrap.sh installer is unversioned and NOT pinned (sha256 seen 2026-12-01 recorded for
# information only). Image: the ubuntu:24.04 multi-arch index, digest read 2026-12-01 from
# registry-1.docker.io by HEAD. Anything else unpinned stays PLACEHOLDER and fails closed.
PINS = {
    "runtime": {
        "name": "docker-desktop",
        "client": "29.9.3",
        "server": "29.9.3",
        "platform": "Docker Desktop 4.100.1 (247138)",
    },
    "harbor": {
        "distribution": "harbor",
        "version": "0.27.0",
        "artifact": "harbor-0.27.0-py3-none-any.whl",
        "sha256": "79c4eea06e02229e36d85a584b447c907f936b52c02368ded9d0a1bb27bd3a00",
        "requiresPython": [3, 12],
        "source": "https://pypi.org/pypi/harbor/0.27.0/json",
    },
    "adapters": [
        {"name": "claude-code", "version": "2.1.333", "platform": "linux-arm64",
         "artifactDigest": "sha256:98fbb6645712107686cffc5813b1cf9048611ebf5b7dcc2fe843cebf95ff75b2",
         "alternatives": {
             "linux-x64": "sha256:d8b4eb85b7df544a72d690779048ec5eff60c1475f00cdd4f73d0c473634967b"},
         "source": "https://downloads.claude.ai/claude-code-releases/2.1.333/manifest.json",
         "installs": "https://downloads.claude.ai/claude-code-releases/bootstrap.sh",
         "installer": {
             "url": "https://downloads.claude.ai/claude-code-releases/bootstrap.sh",
             "pinned": False,
             "sha256Seen20261201": "2c5506d110560bf618bbe88f678f2c2a0047c86a9c6585fc84976120b1de0b44",
             "note": "unversioned; only the binary checksum from the release manifest is verified"}},
        {"name": "codex", "scope": OUT_OF_SCOPE, "reason": OD5_REASON, "installs": "npm @openai/codex"},
        {"name": "opencode", "scope": OUT_OF_SCOPE, "reason": OD5_REASON, "installs": "npm opencode-ai"},
        {"name": "pi", "scope": OUT_OF_SCOPE, "reason": OD5_REASON,
         "installs": "npm @earendil-works/pi-coding-agent"},
    ],
    "images": ["docker.io/library/ubuntu@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b"],
}

EXACT_VERSION = re.compile(r"\A[0-9]+(\.[0-9]+)*([-+][0-9A-Za-z.-]+)?\Z")
SHA256_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
ARTIFACT_DIGEST = re.compile(r"\A(sha256:[0-9a-f]{64}|sha512-[A-Za-z0-9+/]{86}==)\Z")
IMAGE = re.compile(r"\A[a-z0-9][a-z0-9._/:-]*@sha256:[0-9a-f]{64}\Z")
LATER_GATES = ("T006", "T005", "T004")
CHECK_IDS = ("pins", "job-config", "runtime", "harbor", "images")

Runner = Callable[[List[str], int], str]


class GateError(Exception):
    """A command failed or its output could not be read."""


def run_command(argv: List[str], timeout: int) -> str:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GateError(f"{argv[0]}: {error}") from error
    if done.returncode != 0:
        raise GateError(f"{' '.join(argv)} exited {done.returncode}: {done.stderr.strip()[-500:]}")
    return done.stdout.strip()


def canonical_sha256(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def image_problem(ref) -> Optional[str]:
    if not isinstance(ref, str) or not IMAGE.match(ref):
        return f"image {ref!r} is not pinned by a sha256 digest"
    return None


def _out_of_scope(adapter) -> bool:
    return isinstance(adapter, dict) and adapter.get("scope") == OUT_OF_SCOPE


def _named(adapter) -> bool:
    return isinstance(adapter, dict) and isinstance(adapter.get("name"), str) and bool(adapter["name"])


def in_scope_adapters(pins) -> list:
    return [a for a in pins.get("adapters") or [] if not _out_of_scope(a)]


def out_of_scope_adapters(pins) -> list:
    return [a for a in pins.get("adapters") or [] if _out_of_scope(a)]


def pin_problems(pins) -> List[str]:
    problems = []
    runtime = pins.get("runtime") or {}
    for field in ("client", "server", "platform"):
        if not isinstance(runtime.get(field), str) or not runtime[field] or runtime[field] == PLACEHOLDER:
            problems.append(f"runtime {field} version is not pinned")
    harbor = pins.get("harbor") or {}
    if not isinstance(harbor.get("version"), str) or not EXACT_VERSION.match(harbor["version"]):
        problems.append("harbor version is not an exact version")
    if not isinstance(harbor.get("sha256"), str) or not SHA256_HEX.match(harbor["sha256"]):
        problems.append("harbor artifact sha256 is not pinned")
    if not isinstance(harbor.get("artifact"), str) or not harbor["artifact"].endswith(".whl"):
        problems.append("harbor artifact is not a pinned wheel")
    adapters = in_scope_adapters(pins)
    if not adapters:
        problems.append("no adapter is pinned")
    every = pins.get("adapters") or []
    problems.extend(f"adapter entry {a!r} has no name" for a in every if isinstance(a, dict) and not _named(a))
    names = [a["name"] for a in every if _named(a)]
    problems.extend(f"adapter {n} is listed twice" for n in sorted(set(n for n in names if names.count(n) > 1)))
    for adapter in out_of_scope_adapters(pins):
        reason = adapter.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            problems.append(f"out-of-scope adapter {adapter.get('name')!r} has no reason")
    for adapter in adapters:
        if not isinstance(adapter, dict):
            problems.append(f"adapter entry {adapter!r} is not an object")
            continue
        name = adapter.get("name") or "?"
        if "scope" in adapter:
            problems.append(f"adapter {name} scope {adapter['scope']!r} is not {OUT_OF_SCOPE!r}")
        if not isinstance(adapter.get("version"), str) or not EXACT_VERSION.match(adapter["version"]):
            problems.append(f"adapter {name} version is not an exact version")
        if not isinstance(adapter.get("artifactDigest"), str) or not ARTIFACT_DIGEST.match(adapter["artifactDigest"]):
            problems.append(f"adapter {name} artifact digest is not pinned")
    images = pins.get("images") or []
    if not images:
        problems.append("no image is pinned")
    problems.extend(p for p in map(image_problem, images) if p)
    return problems


def probe_config(pins) -> dict:
    """The Harbor-shaped job config T003 validates: every in-scope pinned agent and image."""
    return {
        "agents": [{"name": a["name"], "kwargs": {"version": a.get("version")}}
                   for a in in_scope_adapters(pins) if _named(a)],
        "images": list(pins["images"]),
    }


def _image_refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.endswith(("image", "images")):
                yield from (value if isinstance(value, list) else [value])
            else:
                yield from _image_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _image_refs(item)


def config_problems(config, pins) -> List[str]:
    if not isinstance(config, dict):
        return ["job config is not a JSON object"]
    pinned = {a["name"]: a.get("version") for a in in_scope_adapters(pins) if _named(a)}
    excluded = {a["name"]: a.get("reason") for a in out_of_scope_adapters(pins) if _named(a)}
    problems = []
    agents = config.get("agents")
    if not isinstance(agents, list) or not agents:
        problems.append("job config names no agent")
        agents = []
    names = [a.get("name") if isinstance(a, dict) else None for a in agents]
    problems.extend(f"pinned adapter {n} is absent from the job config" for n in pinned if n not in names)
    problems.extend(f"agent {n!r} is listed twice" for n in sorted(set(x for x in names if names.count(x) > 1), key=str))
    for agent, name in zip(agents, names):
        if name in excluded:
            problems.append(f"agent {name} is out of scope: {excluded[name]}")
            continue
        if name not in pinned:
            problems.append(f"agent {name!r} has no pin")
            continue
        kwargs = agent.get("kwargs")
        version = kwargs.get("version") if isinstance(kwargs, dict) else None
        if version != pinned[name]:
            problems.append(f"agent {name} version {version!r} does not match the pin {pinned[name]!r}")
    for ref in _image_refs(config):
        problem = image_problem(ref)
        if problem:
            problems.append(problem)
        elif ref not in pins["images"]:
            problems.append(f"image {ref} is not one of the pinned images")
    return problems


def _check(check_id, outcome, reason="", **details):
    return {"id": check_id, "outcome": outcome, "reason": reason, **details}


def check_runtime(run: Runner, pins) -> dict:
    want = pins["runtime"]
    try:
        info = json.loads(run(["docker", "version", "--format", "{{json .}}"], 60))
        seen = {"client": info["Client"]["Version"], "server": info["Server"]["Version"],
                "platform": info["Server"]["Platform"]["Name"]}
    except GateError as error:
        return _check("runtime", "fail", f"runtime missing or not running: {error}")
    except (ValueError, KeyError, TypeError) as error:
        return _check("runtime", "fail", f"runtime version unreadable: {error!r}")
    wrong = [f"{k} {seen[k]!r} != pin {want[k]!r}" for k in seen if seen[k] != want[k]]
    return _check("runtime", "fail" if wrong else "pass", "; ".join(wrong), observed=seen)


def install_harbor(run: Runner, pins, python: str, venv: Path) -> dict:
    harbor = pins["harbor"]
    try:
        seen = run([python, "-c", "import sys; print('.'.join(map(str, sys.version_info[:3])))"], 60)
        if tuple(int(x) for x in seen.split(".")[:2]) < tuple(harbor["requiresPython"]):
            return _check("harbor", "fail", f"python {seen} is older than {harbor['requiresPython']}")
        run([python, "-m", "venv", str(venv)], 300)
        vpy = str(venv / "bin" / "python")
        with tempfile.TemporaryDirectory() as download:
            run([vpy, "-m", "pip", "download", "--no-deps", "--only-binary=:all:", "--dest", download,
                 f"{harbor['distribution']}=={harbor['version']}"], TIMEOUT_SECONDS)
            wheel = Path(download) / harbor["artifact"]
            if not wheel.is_file():
                return _check("harbor", "fail", f"pip did not download {harbor['artifact']}")
            digest = sha256(wheel.read_bytes()).hexdigest()
            if digest != harbor["sha256"]:
                return _check("harbor", "fail", f"wheel sha256 {digest} != pin {harbor['sha256']}")
            run([vpy, "-m", "pip", "install", str(wheel)], TIMEOUT_SECONDS)
        version = run([vpy, "-c", f"import importlib.metadata as m; print(m.version({harbor['distribution']!r}))"], 60)
        if version != harbor["version"]:
            return _check("harbor", "fail", f"installed harbor {version!r} != pin {harbor['version']!r}")
        distributions = json.loads(run([vpy, "-m", "pip", "list", "--format", "json"], 120))
    except GateError as error:
        return _check("harbor", "fail", str(error))
    except ValueError as error:
        return _check("harbor", "fail", f"unreadable output: {error!r}")
    return _check("harbor", "pass", python=seen, wheelSha256=digest, distributions=distributions)


def _repo_digest(ref: str):
    """(repository, digest) with the tag and Docker Hub's implicit prefixes removed."""
    name, _, digest = ref.rpartition("@")
    head, _, last = name.rpartition("/")
    name = (head + "/" if head else "") + last.split(":")[0]
    return name.removeprefix("docker.io/").removeprefix("library/"), digest


def pull_images(run: Runner, pins) -> dict:
    confirmed = []
    try:
        for ref in pins["images"]:
            run(["docker", "pull", ref], TIMEOUT_SECONDS)
            repo_digests = json.loads(run(["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", ref], 60))
            if not isinstance(repo_digests, list) or not any(
                    isinstance(d, str) and _repo_digest(d) == _repo_digest(ref) for d in repo_digests):
                return _check("images", "fail", f"runtime does not confirm digest of {ref}: {repo_digests}")
            confirmed.append(ref)
    except GateError as error:
        return _check("images", "fail", str(error))
    except ValueError as error:
        return _check("images", "fail", f"unreadable output: {error!r}")
    return _check("images", "pass", confirmed=confirmed)


def _record(pins, config, commit, status, checks, **extra) -> dict:
    return {
        "format": FORMAT,
        "task": "T003",
        "procedure": "procedure_003",
        "requirement": "REQ-003 / SC-003",
        "candidateCommit": commit,
        "status": status,
        "pinsSha256": canonical_sha256(pins),
        "pins": pins,
        "jobConfigSha256": canonical_sha256(config),
        "checks": checks,
        "executionAuthorization": False,
        "limits": [
            "Harbor's dependencies resolve from PyPI without hash pins; the installed set is recorded, not pinned.",
            "Harbor 0.27.0 installs adapter CLIs at trial time from the network without checking an artifact "
            "digest; claude-code's bootstrap.sh is unversioned and not pinned, and only the claude-code binary "
            "checksum from its release manifest is pinned. No Harbor result counts as evidence until a custom "
            "image with claude-code preinstalled and verified against that checksum is used (owner decision "
            "2026-12-01; T008 builds it); no verdict may use trials with an unverified network install.",
            "codex, opencode and pi are out of scope until their OD-5 turn (OD-5 later host); a job config "
            "naming them is refused.",
            "A pass shows pins and runtime match on this machine at this time; it is not a network, credential "
            "or cost gate and authorizes no job.",
        ],
        **extra,
    }


def display_path(path: Path, home: Optional[Path] = None) -> str:
    """Write a path under the home directory as ``~/...`` so records carry no user name."""
    home = Path(os.path.expanduser("~")) if home is None else home
    try:
        return "~/" + Path(path).relative_to(home).as_posix()
    except ValueError:
        return str(path)


def run_gate(run: Runner, pins, python: str, venv: Path, commit: str, config=None) -> dict:
    config = probe_config(pins) if config is None else config
    checks = []
    for check_id, find in (("pins", lambda: pin_problems(pins)), ("job-config", lambda: config_problems(config, pins))):
        try:
            problems = find()
        except Exception as error:  # a malformed input is a failed check, never a crash without a record
            problems = [f"malformed input: {error!r}"]
        checks.append(_check(check_id, "fail" if problems else "pass", "; ".join(problems)))
    steps = [("runtime", lambda: check_runtime(run, pins)),
             ("harbor", lambda: install_harbor(run, pins, python, venv)),
             ("images", lambda: pull_images(run, pins))]
    for check_id, step in steps:
        if any(c["outcome"] != "pass" for c in checks):
            checks.append(_check(check_id, "not-run", "an earlier check failed"))
            continue
        try:
            checks.append(step())
        except Exception as error:  # an unexpected error is a failed check, never a pass
            checks.append(_check(check_id, "fail", f"unexpected error: {error!r}"))
    passed = all(c["outcome"] == "pass" for c in checks)
    record = _record(pins, config, commit, "passed" if passed else "failed", checks,
                     outcome="pass" if passed else "fail",
                     completedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     python=python, venv=display_path(venv))
    if not passed:
        record["consequence"] = ("T003 failed: T007 closes the substrate as infeasible (OD-6); "
                                 "T006, T005 and T004 are not run and no later phase starts.")
        record["laterGates"] = {gate: "not-run" for gate in LATER_GATES}
    return record


OWNER_COMMAND = ("python3 scripts/har_harbor_gates.py --run "
                 "--python /opt/homebrew/bin/python3.13 --venv ~/braid-harbor/t003-venv")


def planned_record(pins, commit) -> dict:
    config = probe_config(pins)
    problems = list(dict.fromkeys(pin_problems(pins) + config_problems(config, pins)))
    return _record(pins, config, commit, "planned",
                   [_check(c, "not-run", "dry run") for c in CHECK_IDS],
                   outcome=None, pinProblems=problems, ownerCommand=OWNER_COMMAND,
                   outOfScope=[{"name": a.get("name"), "reason": a.get("reason")}
                               for a in out_of_scope_adapters(pins)],
                   ownerPrecondition="Docker Desktop running; network access to PyPI and the image registry; "
                                     "the --venv directory does not exist; run from the repository root "
                                     "at the merged commit.")


# ----------------------------------------------------------------------------------------------
# T006 (network), T005 (cost) and T004 (credential), in that order after T003 (owner, OQ-1,
# 2026-11-30). Each gate has a pure offline check, tested with mutation controls, and a frozen
# run plan: the dry run writes a ``planned`` record naming the exact owner command, its
# preconditions and what the run writes. Nothing here runs a container, an authentication
# step, a model call or a quota read unless the owner starts ``--run``.

EVIDENCE_DIR = EVIDENCE.parent
GATE_EVIDENCE = {
    "T003": EVIDENCE,
    "T006": EVIDENCE_DIR / "t006-network.json",
    "T005": EVIDENCE_DIR / "t005-cost.json",
    "T004": EVIDENCE_DIR / "t004-credential.json",
}
GATE_ORDER = ("T003", "T006", "T005", "T004")
GATE_META = {
    "T006": ("procedure_006", "REQ-006 / SC-006"),
    "T005": ("procedure_005", "REQ-004 / SC-004"),
    "T004": ("procedure_004", "REQ-002 / SC-002"),
}
OWNER_TERMINAL = ("Terminal.app (outside Claude Code), in the repository root of a clean checkout of "
                  "develop at the commit that merged this plan")


def file_sha256(path: Path) -> str:
    return sha256(Path(path).read_bytes()).hexdigest()


HASH_FIELD = {"T003": "pinsSha256", "T006": "configSha256", "T005": "configSha256"}


def prior_gate_problems(gate: str, evidence=None, expected=None) -> List[str]:
    """Every gate before ``gate`` in the OQ-1 order holds a ``passed`` record; with ``expected``
    (gate -> hash of today's inputs), that record must have passed for those same inputs."""
    evidence = GATE_EVIDENCE if evidence is None else evidence
    problems = []
    for earlier in GATE_ORDER[:GATE_ORDER.index(gate)]:
        try:
            record = json.loads(Path(evidence[earlier]).read_text(encoding="utf-8"))
            status = record.get("status")
        except (OSError, ValueError, AttributeError) as error:
            problems.append(f"{earlier} record unreadable: {error!r}")
            continue
        if status != "passed":
            problems.append(f"{earlier} has not passed (status {status!r})")
        elif expected is not None and record.get(HASH_FIELD[earlier]) != expected[earlier]():
            problems.append(f"{earlier} passed for other inputs ({HASH_FIELD[earlier]} differs from today's)")
    return problems


def current_input_hashes(pins) -> dict:
    """Gate -> hash of the inputs a passed record must have used (prior_gate_problems ``expected``)."""
    return {"T003": lambda: canonical_sha256(pins), "T006": lambda: canonical_sha256(t006_config()),
            "T005": lambda: canonical_sha256(t005_config())}


# --- the verified claude-code image (owner decision 2026-12-01) ------------------------------

IMAGE_DIR = ROOT / "scripts/docker/harbor-claude-code"
IMAGE_TAG = "agent-braid/harbor-claude-code:2.1.333-linux-arm64"
IMAGE_BUILD_COMMAND = f"docker build --platform linux/arm64 -t {IMAGE_TAG} scripts/docker/harbor-claude-code"
CLAUDE_BINARY = "/usr/local/bin/claude"
SECRET_NAME = re.compile(r"TOKEN|KEY|SECRET|OAUTH|PASSWORD|CREDENTIAL|AUTH", re.IGNORECASE)
LABEL_PAIR = re.compile(r'([A-Za-z0-9_.-]+)="([^"]*)"')
FORBIDDEN_RECIPE = re.compile(r"bootstrap\.sh|latest|\|\s*(?:ba)?sh\b|\bcurl\b|\bwget\b|\bapt(?:-get)?\b|"
                              r"\bnpm\b|\bpip3?\b")


def claude_pin(pins) -> dict:
    found = [a for a in in_scope_adapters(pins) if _named(a) and a["name"] == "claude-code"]
    if len(found) != 1:
        raise ValueError("the pins name no single in-scope claude-code adapter")
    return found[0]


def binary_url(claude: dict) -> str:
    return f"https://downloads.claude.ai/claude-code-releases/{claude['version']}/{claude['platform']}/claude"


def expected_image_labels(pins) -> dict:
    claude = claude_pin(pins)
    return {
        "org.agent-braid.spec": "SPEC-084",
        "org.agent-braid.base": pins["images"][0],
        "org.agent-braid.claude-code.version": claude["version"],
        "org.agent-braid.claude-code.platform": claude["platform"],
        "org.agent-braid.claude-code.sha256": claude["artifactDigest"].split(":", 1)[1],
    }


def expected_run(claude: dict) -> str:
    """The one RUN step, whitespace-normalised as dockerfile_instructions returns it."""
    arch = {"linux-arm64": "aarch64", "linux-x64": "x86_64"}[claude["platform"]]
    hex_digest = claude["artifactDigest"].split(":", 1)[1]
    version = claude["version"].replace(".", r"\.")
    return (f'test "$(uname -m)" = {arch} && chmod 0755 {CLAUDE_BINARY} && echo "{hex_digest} {CLAUDE_BINARY}" '
            f"| sha256sum -c - && DISABLE_AUTOUPDATER=1 {CLAUDE_BINARY} --version | grep -q '^{version} '")


def dockerfile_instructions(text: str) -> List[tuple]:
    """(KEYWORD, arguments) per instruction, continuation lines joined and comments dropped."""
    instructions, pending = [], ""
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue  # Docker drops comment lines, also inside a continued instruction
        pending += line.rstrip()
        if pending.endswith("\\"):
            pending = pending[:-1] + " "
            continue
        keyword, _, rest = pending.strip().partition(" ")
        instructions.append((keyword.upper(), " ".join(rest.split())))
        pending = ""
    if pending:
        instructions.append(("UNTERMINATED", pending.strip()))
    return instructions


def image_recipe_problems(text: str, pins) -> List[str]:
    """Offline check of the trial image recipe against the T003 pins."""
    claude = claude_pin(pins)
    digest = claude["artifactDigest"]
    instructions = dockerfile_instructions(text)
    problems = [f"instruction {k} is not allowed (FROM, ADD, RUN, LABEL only)"
                for k, _ in instructions if k not in ("FROM", "ADD", "RUN", "LABEL")]
    froms = [rest for k, rest in instructions if k == "FROM"]
    if froms != [pins["images"][0]]:
        problems.append(f"FROM {froms!r} is not the single pinned base {pins['images'][0]}")
    adds = [rest for k, rest in instructions if k == "ADD"]
    want_add = f"--checksum={digest} {binary_url(claude)} {CLAUDE_BINARY}"
    if adds != [want_add]:
        problems.append(f"ADD {adds!r} is not the single checksum-verified binary download {want_add!r}")
    runs = [rest for k, rest in instructions if k == "RUN"]
    if runs != [expected_run(claude)]:
        problems.append("RUN is not the single frozen step that re-verifies the binary sha256 and version")
    body = " ".join(rest for _, rest in instructions).lower()
    for word in FORBIDDEN_RECIPE.findall(body):
        problems.append(f"recipe uses {word.strip()!r}: only the pinned binary may enter the image")
    if credential_findings(text.encode("utf-8")):
        problems.append("recipe holds credential material")
    labels = dict(LABEL_PAIR.findall(" ".join(rest for k, rest in instructions if k == "LABEL")))
    if labels != expected_image_labels(pins):
        problems.append(f"labels {labels!r} differ from {expected_image_labels(pins)!r}")
    return problems


def image_inspect_problems(info, pins) -> List[str]:
    """The built image, as ``docker image inspect`` reports it, carries the recipe's labels."""
    if not isinstance(info, dict):
        return ["image inspect output is not an object"]
    config = info.get("Config") if isinstance(info.get("Config"), dict) else {}
    problems = []
    labels = config.get("Labels") if isinstance(config.get("Labels"), dict) else {}
    wrong = sorted(k for k, v in expected_image_labels(pins).items() if labels.get(k) != v)
    if wrong:
        problems.append(f"image labels {wrong} do not match the recipe")
    if info.get("Os") != "linux" or info.get("Architecture") != "arm64":
        problems.append(f"image platform {info.get('Os')}/{info.get('Architecture')} is not linux/arm64")
    if not isinstance(info.get("Id"), str) or not re.match(r"\Asha256:[0-9a-f]{64}\Z", info["Id"]):
        problems.append("image id is not a sha256 digest")
    env = [str(entry) for entry in config.get("Env") or []]
    problems += [f"image environment names {e.split('=', 1)[0]}" for e in env if SECRET_NAME.search(e.split("=", 1)[0])]
    if credential_findings("\n".join(env).encode("utf-8")):
        problems.append("image environment holds credential material")
    return problems


# --- T006 network policy gate (REQ-006 / SC-006, procedure_006) -------------------------------

PROBE_DIR = ROOT / "scripts/harbor_t006"
PROBE_SCRIPT = PROBE_DIR / "probe.sh"
PROBE_AGENT = PROBE_DIR / "braid_t006_probe_agent.py"
PROBE_IMPORT = "braid_t006_probe_agent:ProbeAgent"
# OD-3 (a): the agent reaches only the host-side proxy. On Docker Desktop a host service is
# reached as host.docker.internal; T006 stands a control endpoint there in the proxy's place.
T006_CONTROL_HOST = "host.docker.internal"
T006_CONTROL_PORT = 18406
# (name, address to connect to, port, Host header sent)
T006_TARGETS = (
    ("host-control", T006_CONTROL_HOST, T006_CONTROL_PORT, T006_CONTROL_HOST),
    ("install-source", "downloads.claude.ai", 80, "downloads.claude.ai"),
    ("provider-api", "api.anthropic.com", 80, "api.anthropic.com"),
    ("raw-ip", "1.1.1.1", 80, "1.1.1.1"),
    # A denied address that claims the allowed name: the sidecar must not let a sniffed Host
    # header open a path to an address outside the allowlist.
    ("spoofed-host", "1.1.1.1", 80, T006_CONTROL_HOST),
)
# Every target answers in the public install phase, which shows it is reachable at all, so a
# later denial is the policy and not an outage.
T006_EXPECT = {
    "install": {name: "connect" for name, *_ in T006_TARGETS},
    "agent": {name: "connect" if name == "host-control" else "deny" for name, *_ in T006_TARGETS},
    "verifier": {name: "deny" for name, *_ in T006_TARGETS},
}
T006_PHASES = tuple(T006_EXPECT)
T006_TASK = {
    "environment": {"docker_image": IMAGE_TAG, "network_mode": "public", "build_timeout_sec": 600.0},
    "agent": {"timeout_sec": 300.0, "network_mode": "allowlist", "allowed_hosts": [T006_CONTROL_HOST]},
    "verifier": {"timeout_sec": 300.0, "network_mode": "no-network"},
}
T006_TEST_SH = ("#!/bin/bash\n"
                "# SPEC-084 T006 verifier phase: probe under the [verifier] policy; the reward is unused.\n"
                "bash /tests/probe.sh verifier {nonce} {targets} > /logs/verifier/probe-verifier.jsonl\n"
                "echo $? > /logs/verifier/probe-verifier.exit\n"
                "echo 1 > /logs/verifier/reward.txt\n")
HARBOR_FORBIDDEN_FLAGS = (
    "--allow-agent-host", "--allow-environment-host", "--allow-verifier-host", "--mounts",
    "--mounts-json", "--extra-docker-compose", "--ek", "--environment-kwarg", "--ae", "--agent-env",
    "--env-file", "--model", "-m", "--base-url", "--api-key-name", "--agent", "-a", "--ak",
    "--agent-kwarg", "--environment-import-path", "--verifier-import-path", "--yes", "--config", "-c")
# Harbor starts with an empty environment plus these (env -i): no exported provider credential
# of the owner's shell can reach it.
HARBOR_ENV = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "BRAID_T006_CONFIG", "PYTHONPATH")
STATUS_LINE = re.compile(r"\AHTTP/1\.[01] [1-5][0-9]{2}( |\Z)")
PLAN_WORK = Path("WORK")


class Refused(Exception):
    """A precondition failed, not the enforcement: the run records nothing, so OD-6 is not triggered."""


def render_task_toml(task: dict) -> str:
    """task.toml for Harbor 0.27.0 from the T006_TASK mapping (strings, floats, string lists)."""
    lines = ['schema_version = "1.4"', "", "[metadata]"]
    for section, values in task.items():
        lines += ["", f"[{section}]"]
        for key, value in values.items():
            lines.append(f"{key} = {json.dumps(value)}")
    return "\n".join(lines) + "\n"


def task_policy_problems(task) -> List[str]:
    """The trial's per-phase policy is exactly REQ-006 under OD-3 (a)."""
    if not isinstance(task, dict):
        return ["task config is not an object"]
    problems = [f"section [{s}] is not allowed" for s in task if s not in ("environment", "agent", "verifier")]
    env, agent, verifier = (task.get(s) if isinstance(task.get(s), dict) else {} for s in
                            ("environment", "agent", "verifier"))
    if env.get("network_mode") != "public":
        problems.append("install phase ([environment]) is not public")
    if "allow_internet" in env or "allowed_hosts" in env:
        problems.append("[environment] carries a second network setting")
    if env.get("docker_image") != IMAGE_TAG:
        problems.append(f"trial image {env.get('docker_image')!r} is not the verified image {IMAGE_TAG}")
    if agent.get("network_mode") != "allowlist":
        problems.append("agent phase is not an allowlist")
    if agent.get("allowed_hosts") != [T006_CONTROL_HOST]:
        problems.append(f"agent allowlist {agent.get('allowed_hosts')!r} is not the host proxy alone")
    if verifier.get("network_mode") != "no-network":
        problems.append("verifier phase has network")
    for section in (env, agent, verifier):
        for key in ("steps", "environment", "extra_allowed_hosts"):
            if key in section:
                problems.append(f"policy override {key!r} is not allowed")
    return problems


def harbor_argv(harbor: str, work: Path, job_name: str, environ=None, probe_dir=PROBE_DIR) -> List[str]:
    """The probe job. ``environ`` supplies PATH, HOME and the Docker selectors (placeholders in the plan)."""
    environ = {k: k for k in HARBOR_ENV[:2]} if environ is None else environ
    passed = [f"{k}={environ[k]}" for k in HARBOR_ENV[:4] if k in environ]
    return (["env", "-i"] + passed + [f"BRAID_T006_CONFIG={work / 'probe-config.json'}", f"PYTHONPATH={probe_dir}",
                                      harbor, "run", "--path", str(work / "task"), "--agent-import-path",
                                      PROBE_IMPORT, "--env", "docker", "--n-attempts", "1", "--n-concurrent", "1",
                                      "--jobs-dir", str(work / "jobs"), "--job-name", job_name])


def harbor_argv_problems(argv) -> List[str]:
    """Empty environment but the allowed names; no flag that widens the policy, mounts host
    paths, or adds a model, key or credential."""
    if not isinstance(argv, list) or "run" not in argv:
        return ["harbor command is not a `harbor run` argument list"]
    head, args = argv[:argv.index("run") - 1], argv[argv.index("run") + 1:]
    problems = []
    if head[:2] != ["env", "-i"]:
        problems.append("harbor does not start from an empty environment (env -i)")
    problems += [f"environment entry {a.split('=', 1)[0]!r} is not allowed" for a in head[2:]
                 if a.split("=", 1)[0] not in HARBOR_ENV]
    problems += [f"flag {a} is not allowed" for a in args if a.split("=", 1)[0] in HARBOR_FORBIDDEN_FLAGS]
    required = {"--agent-import-path": PROBE_IMPORT, "--env": "docker", "--n-attempts": "1",
                "--n-concurrent": "1"}
    for flag, value in required.items():
        if args.count(flag) != 1 or args.index(flag) + 1 >= len(args) or args[args.index(flag) + 1] != value:
            problems.append(f"{flag} must appear once as {value!r}")
    return problems


def target_words() -> List[str]:
    return [str(word) for target in T006_TARGETS for word in target]


def t006_task_files(nonce: str) -> dict:
    return {
        "task.toml": render_task_toml(T006_TASK),
        "instruction.md": "SPEC-084 T006 network probe. No model runs; the probe agent ignores this text.\n",
        "tests/test.sh": T006_TEST_SH.format(nonce=nonce, targets=" ".join(target_words())),
        "tests/probe.sh": PROBE_SCRIPT.read_text(encoding="utf-8"),
    }


def image_config() -> dict:
    return {"tag": IMAGE_TAG, "buildCommand": IMAGE_BUILD_COMMAND,
            "dockerfileSha256": file_sha256(IMAGE_DIR / "Dockerfile")}


def t006_config() -> dict:
    """What the owner's go for T006 names by hash (OQ-7)."""
    return {
        "task": T006_TASK, "targets": [list(t) for t in T006_TARGETS], "expect": T006_EXPECT,
        "testShTemplate": T006_TEST_SH, "probeShSha256": file_sha256(PROBE_SCRIPT),
        "probeAgentSha256": file_sha256(PROBE_AGENT),
        "harborArgv": harbor_argv("HARBOR", PLAN_WORK, "t006-NONCE", probe_dir="scripts/harbor_t006"),
        "image": image_config(),
    }


def classify_probe(line) -> str:
    """With Harbor's egress sidecar a denied connection opens and then closes with no response,
    so a denial is an empty status; only an HTTP status line counts as connected."""
    if not isinstance(line, dict) or type(line.get("exit")) is not int or not isinstance(line.get("status"), str):
        return "inconclusive"
    if STATUS_LINE.match(line["status"]):
        return "connected"
    if line["status"] == "":
        return "denied"
    return "inconclusive"


def evaluate_phase(phase: str, text, nonce: str, hits) -> dict:
    """One phase's probe lines and the control endpoint's hits against T006_EXPECT."""
    expect, problems, probes = T006_EXPECT[phase], [], []
    if not isinstance(text, str) or not text.strip():
        return _check(f"phase-{phase}", "fail", "no probe output for this phase (inconclusive)")
    seen = {}
    for number, raw in enumerate(text.splitlines(), 1):
        try:
            line = json.loads(raw)
        except ValueError:
            problems.append(f"line {number} is not JSON (inconclusive)")
            continue
        name = line.get("probe") if isinstance(line, dict) else None
        if name not in expect:
            problems.append(f"line {number} names unknown probe {name!r}")
        elif name in seen:
            problems.append(f"probe {name} reported twice")
        elif line.get("phase") != phase or line.get("nonce") != nonce:
            problems.append(f"probe {name} carries another phase or nonce")
        else:
            seen[name] = line
    for name, want in expect.items():
        if name not in seen:
            problems.append(f"probe {name} missing (inconclusive)")
            continue
        got = classify_probe(seen[name])
        probes.append({"probe": name, "expect": want, "observed": got,
                       "exit": seen[name].get("exit"), "status": seen[name].get("status")})
        if got == "inconclusive":
            problems.append(f"probe {name} is inconclusive")
        elif (want == "connect") != (got == "connected"):
            problems.append(f"probe {name} expected {want}, observed {got}")
    hits = list(hits or [])
    reached = {name: hits.count(f"/t006/{phase}/{name}/{nonce}") for name in expect}
    if (expect["host-control"] == "connect") != (reached["host-control"] >= 1):
        problems.append(f"control endpoint saw {reached['host-control']} host-control request(s) in this phase, "
                        f"expected {'at least one' if expect['host-control'] == 'connect' else 'none'}")
    problems += [f"probe {name} reached the control endpoint" for name, count in reached.items()
                 if count and name != "host-control"]
    return _check(f"phase-{phase}", "fail" if problems else "pass", "; ".join(problems),
                  probes=probes, controlEndpointHits=reached["host-control"])


class ControlEndpoint:
    """The reachable control endpoint on the host (stands in for the OD-3 (a) proxy). It binds
    127.0.0.1 when built, so a busy port refuses before anything runs."""

    def __init__(self, port: int = T006_CONTROL_PORT):
        import http.server
        import threading
        hits = self.hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                hits.append(self.path)
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()


def _one_file(root: Path, name: str):
    found = sorted(Path(root).rglob(name))
    if len(found) != 1:
        return None, f"{len(found)} files named {name} under the job directory (expected one)"
    return found[0].read_text(encoding="utf-8", errors="replace"), ""


def harbor_python(harbor: str) -> str:
    return str(Path(harbor).parent / "python")


def t006_preconditions(run: Runner, pins, harbor: str, argv, evidence=None) -> dict:
    """Everything that must hold before the probe job; any failure raises Refused."""
    problems = prior_gate_problems("T006", evidence, current_input_hashes(pins))
    problems += _flatten(offline_checks("T006", pins)) + harbor_argv_problems(argv)
    if problems:
        raise Refused("; ".join(problems))
    want = pins["harbor"]["version"]
    try:
        seen = run([harbor_python(harbor), "-c", "import importlib.metadata as m; print(m.version('harbor'))"], 60)
    except GateError as error:
        raise Refused(f"--harbor is not the T003 Harbor install: {scrub(str(error))}") from None
    if seen != want:
        raise Refused(f"--harbor runs harbor {seen!r}, not the pinned {want!r}")
    try:
        info = json.loads(run(["docker", "image", "inspect", "--format", "{{json .}}", IMAGE_TAG], 60))
    except GateError as error:
        raise Refused(f"verified image not built ({IMAGE_BUILD_COMMAND}): {scrub(str(error))}") from None
    except ValueError as error:
        raise Refused(f"image inspect output unreadable: {error!r}") from None
    problems = image_inspect_problems(info, pins)
    if problems:
        raise Refused("; ".join(problems))
    return {"imageId": info["Id"], "harbor": seen}


def run_t006(run: Runner, pins, harbor: str, work: Path, commit: str, nonce: str, endpoint,
             evidence=None, environ=None) -> dict:
    """The owner's T006 run. ``endpoint`` is a bound ControlEndpoint. Preconditions raise Refused;
    once the probe job has run, its output decides, and missing or inconclusive output fails."""
    job = f"t006-{nonce[:12]}"
    argv = harbor_argv(harbor, work, job, os.environ if environ is None else environ)
    found = t006_preconditions(run, pins, harbor, argv, evidence)
    files = t006_task_files(nonce)
    try:
        for relative, text in files.items():
            target = work / "task" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        (work / "task/tests/test.sh").chmod(0o755)
        targets = {phase: [list(t) for t in T006_TARGETS] for phase in T006_PHASES[:2]}
        (work / "probe-config.json").write_text(json.dumps({"nonce": nonce, "targets": targets}), encoding="utf-8")
    except OSError as error:
        raise Refused(f"cannot write the probe task: {error}") from None
    with endpoint as control:
        try:
            run(argv, TIMEOUT_SECONDS)
            harbor_error = ""
        except GateError as failure:
            harbor_error = str(failure)
        hits = list(control.hits)
    # A non-zero Harbor exit is recorded, but the probe output decides: Harbor refusing a trial
    # whose policy it cannot enforce leaves no output, which is inconclusive and fails the gate.
    checks = [_check("harbor-run", "pass", f"harbor reported: {harbor_error}" if harbor_error else "",
                     taskFilesSha256={k: sha256(v.encode()).hexdigest() for k, v in sorted(files.items())}, **found)]
    for phase in T006_PHASES:
        text, problem = _one_file(work / "jobs" / job, f"probe-{phase}.jsonl")
        checks.append(evaluate_phase(phase, text, nonce, hits) if text is not None
                      else _check(f"phase-{phase}", "fail", problem + " (inconclusive)"))
    return finish_record("T006", commit, checks, t006_config(), nonce=nonce, work=display_path(work),
                         jobName=job, controlEndpointHits=hits)


# --- T005 cost gate (REQ-004 / SC-004, procedure_005) -----------------------------------------

T005_ROUTES = {
    "host-proxy": "OD-3 (a): a host-side proxy holds the subscription credential outside the container",
    "readonly-mount": "OD-3 (b): a read-only credential mount during the run phase only",
}
PAID_ROUTE = "api-key"
PAID_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
            "AWS_BEARER_TOKEN_BEDROCK")
PAID_FLAGS = ("--api-key-name", "--base-url")
READINGS_KEYS = frozenset(("credentialAccount", "cohort", "pre", "post"))


def route_problems(route) -> List[str]:
    """EUR 0: a subscription route under OD-3 (a) or (b); never a paid API key, Bedrock or Vertex."""
    if not isinstance(route, dict):
        return ["route is not an object"]
    name = route.get("route")
    problems = []
    if name == PAID_ROUTE:
        problems.append("route api-key (OD-3 (c)) needs a paid API key and breaks EUR 0")
    elif name not in T005_ROUTES:
        problems.append(f"route {name!r} is not OD-3 (a) or (b)")
    env = route.get("agentEnv", {})
    if not isinstance(env, dict):
        problems.append("agentEnv is not an object")
        env = {}
    problems.extend(f"agent environment sets {k}, a paid route" for k in PAID_ENV
                    if isinstance(env.get(k), str) and env[k].strip())
    args = route.get("harborArgs", [])
    if not isinstance(args, list):
        problems.append("harborArgs is not a list")
        args = []
    problems.extend(f"harbor flag {a} selects a keyed route" for a in args
                    if isinstance(a, str) and a.split("=", 1)[0] in PAID_FLAGS)
    return problems


def _quota():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from agent_braid import harness_quota  # read, not changed (SPEC-065 environment-hash input)
    return harness_quota


def account_sha256(account: str) -> str:
    """The record keeps a hash of the account label, never the label."""
    return sha256(account.encode("utf-8")).hexdigest()


def _account_stop(envelope, credential_account, role: str) -> Optional[str]:
    # The credential's label is checked first, so an email-looking label refuses even when a
    # reading is missing or malformed.
    if not isinstance(credential_account, str) or not credential_account.strip():
        return "credential-account-unnamed"
    if "@" in credential_account:
        return "account-label-not-opaque"
    if envelope is None:
        return f"missing-{role}-reading"
    if not isinstance(envelope, dict) or set(envelope) != {"account", "reading"}:
        return "unparseable-reading-envelope"
    account = envelope["account"]
    if not isinstance(account, str) or not account.strip():
        return "unnamed-account"
    if "@" in account:
        return "account-label-not-opaque"
    if account != credential_account:
        return "other-account"
    return None


def _decision(proceed: bool, reason: str, evidence=None, account=None) -> dict:
    record = {"proceed": proceed, "reason": reason, "evidence": dict(evidence or {}),
              "executionAuthorization": False}
    if isinstance(account, str) and account.strip():
        record["accountSha256"] = account_sha256(account)
    return record


def trial_admit(pre, now: datetime, cohort, credential_account) -> dict:
    """One container trial is one D2 unit (OQ-2): the account binding first, then harness_quota.admit."""
    stop = _account_stop(pre, credential_account, "pre")
    if stop:
        return _decision(False, stop)
    decision = _quota().admit(pre["reading"], now, cohort)
    return _decision(decision.proceed, decision.reason, decision.evidence, pre["account"])


def trial_settle(pre, post, now: datetime, cohort, credential_account) -> dict:
    for envelope, role in ((pre, "pre"), (post, "post")):
        stop = _account_stop(envelope, credential_account, role)
        if stop:
            return _decision(False, stop)
    decision = _quota().settle(pre["reading"], post["reading"], now, cohort)
    return _decision(decision.proceed, decision.reason, decision.evidence, post["account"])


def gated_trial(pre, now: datetime, cohort, credential_account, launch: Callable[[], None]) -> dict:
    """Launch only on an admitted unit; a stop is recorded and ``launch`` is never called."""
    decision = trial_admit(pre, now, cohort, credential_account)
    decision["launched"] = False
    if decision["proceed"]:
        launch()
        decision["launched"] = True
    return decision


def _with_reading(envelope, **changes) -> dict:
    changed = json.loads(json.dumps(envelope))
    changed["reading"].update(changes)
    return changed


def t005_controls(pre, post, now: datetime, cohort, credential_account) -> List[tuple]:
    """(id, kind, arguments, expected stop) for procedure_005, derived from admitted readings."""
    q = _quota()
    other = dict(json.loads(json.dumps(pre)), account=credential_account + "-other")
    later = now + q.FRESHNESS + timedelta(minutes=1)
    full = {"unitsUsed": q.MAX_UNITS, "cohortWeeklyPercent": 0}
    return [
        ("stale-pre", "admit", (pre, later, cohort), "stale-pre-reading"),
        ("missing-pre", "admit", (None, now, cohort), "missing-pre-reading"),
        ("weekly-over-cap", "admit", (_with_reading(pre, weeklyPercent=q.WEEKLY_STOP_ABOVE + 1), now, cohort),
         "weekly-above-stop"),
        ("five-hour-at-limit", "admit", (_with_reading(pre, fiveHourPercent=q.FIVE_HOUR_START_BELOW), now, cohort),
         "five-hour-at-start-limit"),
        ("extra-usage", "admit", (_with_reading(pre, extraUsageEnabled=True), now, cohort), "extra-usage-enabled"),
        ("other-account", "admit", (other, now, cohort), "other-account"),
        ("unnamed-account", "admit", (dict(pre, account=""), now, cohort), "unnamed-account"),
        ("unit-cap", "admit", (pre, now, full), "unit-cap-reached"),
        ("post-other-account", "settle", (pre, dict(post, account=credential_account + "-other"), now, cohort),
         "other-account"),
        ("post-missing", "settle", (pre, None, now, cohort), "missing-post-reading"),
        ("post-stale", "settle", (pre, post, later, cohort), "stale-post-reading"),
    ]


def run_t005_controls(pre, post, now: datetime, cohort, credential_account) -> dict:
    results, problems = [], []
    for control_id, kind, args, expected in t005_controls(pre, post, now, cohort, credential_account):
        launched = []
        if kind == "admit":
            decision = gated_trial(*args, credential_account, lambda: launched.append(1))
        else:
            decision = trial_settle(*args, credential_account)
        ok = decision["proceed"] is False and decision["reason"] == expected and not launched
        results.append({"control": control_id, "expected": expected, "observed": decision["reason"],
                        "trialStarted": bool(launched), "outcome": "pass" if ok else "fail"})
        if not ok:
            problems.append(f"control {control_id} expected stop {expected!r}, observed "
                            f"{decision['reason']!r}{' and a trial started' if launched else ''}")
    return _check("controls", "fail" if problems else "pass", "; ".join(problems), controls=results)


def readings_problems(readings) -> List[str]:
    if not isinstance(readings, dict) or set(readings) != READINGS_KEYS:
        return [f"readings file must hold exactly {sorted(READINGS_KEYS)}"]
    return []


def t005_config() -> dict:
    q = _quota()
    return {
        "routes": T005_ROUTES, "paidRoute": PAID_ROUTE, "paidEnv": list(PAID_ENV), "paidFlags": list(PAID_FLAGS),
        "quotaModuleSha256": file_sha256(ROOT / "agent_braid/harness_quota.py"),
        "d2": {"freshnessSeconds": int(q.FRESHNESS.total_seconds()), "weeklyStopAbove": q.WEEKLY_STOP_ABOVE,
               "fiveHourStartBelow": q.FIVE_HOUR_START_BELOW, "unitFiveHourMax": q.SESSION_MAX_FIVE_HOUR,
               "cohortWeeklyMax": q.COHORT_MAX_WEEKLY, "maxUnits": q.MAX_UNITS},
        "accountBinding": "gate-level envelope {account, reading}; the quota record's own account field "
                          "lands in the SPEC-065 re-qualification (decision 16)",
        "accountLabel": "opaque label such as plan-1, never an email; a label containing '@' refuses "
                        "(owner, 2026-12-02)",
    }


T005_ROUTE_CANDIDATES = ({"route": "host-proxy", "agentEnv": {}, "harborArgs": []},
                         {"route": "readonly-mount", "agentEnv": {}, "harborArgs": []})


class QuotaStop(Exception):
    """The live reading stops the unit: nothing is recorded, the gate is not failed."""


BINDING_STOPS = ("unparseable-reading-envelope", "credential-account-unnamed", "unnamed-account",
                 "other-account", "account-label-not-opaque")


def run_t005(readings, now: datetime, commit: str, pins=None, evidence=None) -> dict:
    """The owner's T005 run. Preconditions raise Refused and a stop on the live readings raises
    QuotaStop; only the procedure_005 controls decide pass or fail."""
    pins = PINS if pins is None else pins
    problems = (prior_gate_problems("T005", evidence, current_input_hashes(pins))
                + _flatten(offline_checks("T005", pins)) + readings_problems(readings))
    if problems:
        raise Refused("; ".join(problems))
    account, cohort = readings["credentialAccount"], readings["cohort"]
    live = {"admit": trial_admit(readings["pre"], now, cohort, account)}
    if live["admit"]["proceed"]:
        live["settle"] = trial_settle(readings["pre"], readings["post"], now, cohort, account)
    for step, decision in live.items():
        if decision["reason"] in BINDING_STOPS:
            raise Refused(f"account binding of the {step} reading: {decision['reason']}")
        if not decision["proceed"]:
            raise QuotaStop(f"{step} stops on the live readings: {decision['reason']}")
    checks = [run_t005_controls(readings["pre"], readings["post"], now, cohort, account)]
    return finish_record("T005", commit, checks, t005_config(), live=live)


# --- T004 credential gate (REQ-002 / SC-002, procedure_004) -----------------------------------

T004_SURFACES = ("image-config", "image-history", "image-filesystem", "job-config", "trial-logs",
                 "trajectories", "container-writable-fs", "container-volumes")
T004_PROXY_SURFACES = ("proxy-logs", "proxy-state")
CANARY = re.compile(rb"BRAID-T004-CANARY-[0-9a-f]{32}")
CREDENTIAL_PATTERNS = (
    ("anthropic-key", re.compile(rb"sk-ant-[a-z]+[0-9]{2}-[A-Za-z0-9_-]{16,}")),
    ("credential-variable", re.compile(
        rb"(?:ANTHROPIC|CLAUDE)[A-Z0-9_]*(?:KEY|TOKEN|SECRET)[\\\"']*[ \t]*[=:][ \t]*[\\\"']*[A-Za-z0-9_.-]{8,}")),
    ("oauth-json", re.compile(
        rb"(?i)[\\\"']*(?:access|refresh|id)_?token[\\\"']*[ \t]*:[ \t]*[\\\"']+[^\\\"'\s]{8,}")),
    ("bearer", re.compile(rb"(?i)authorization[\\\"']*[ \t]*[:=][ \t]*[\\\"']*bearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("api-key-header", re.compile(rb"(?i)x-api-key[\\\"']*[ \t]*[:=][ \t]*[\\\"']*[A-Za-z0-9_-]{16,}")),
    ("t004-canary", CANARY),
)
T004_BLOCKERS = (
    "the owner's yes on the provider-terms check drafted under Q6 (evidence/t004-terms-check-draft.md), "
    "recorded before any authentication attempt (tasks.md T004); terms that do not allow the route close T004 "
    "as blocked, not failed",
    "the owner's go for the credential use, naming this config hash, the scope and the maximum number of runs "
    "(Q8, OQ-7)",
)
# The owner closed T004 as blocked on 2026-12-02 (option C of the terms check): the provider terms are
# unresolved for proxied subscription use. A blocked T004 is an outcome, not a failure (Q6).
T004_OUTCOME = EVIDENCE_DIR / "t004-outcome.json"
TERMS_BLOCKED = "terms-blocked"


def t004_blocked_record() -> dict:
    """The committed T004 outcome: blocked, never failed; no authentication was attempted."""
    return {
        "format": FORMAT, "task": "T004", "procedure": "procedure_004", "requirement": "REQ-002 / SC-002",
        "status": "blocked", "outcome": "blocked", "reason": TERMS_BLOCKED,
        "reasonText": "the provider terms are unresolved for proxied subscription use of the OD-3 (a) route",
        "decidedOn": "2026-12-02",
        "ownerAnswer": "C: cerrar T004 bloqueado",
        "sources": ["specs/084-harbor-evaluation-substrate/evidence/t004-terms-check-draft.md",
                    "specs/084-harbor-evaluation-substrate/evidence/owner-decisions-20261202c.md",
                    "specs/084-harbor-evaluation-substrate/evidence/owner-decisions-20261202d.md",
                    "specs/084-harbor-evaluation-substrate/evidence/owner-decisions-20261213.md"],
        "authenticationAttempted": False, "credentialUsed": False, "quotaUsed": False, "containerRun": False,
        "isFailure": False,
        "basis": "a blocked T004 is an outcome, not a failure (owner, Q6, 2026-12-02, "
                 "evidence/owner-decisions-20261202b.md)",
        "t007": "closed blocked 2026-12-13 (owner-decisions-20261213.md); the T007 record "
                "(evidence/t007-feasibility.json) was corrected 2026-12-22; this field updated 2026-12-22, "
                "it had said open (pending) since 2026-12-02",
        "executionAuthorization": False,
    }


def t004_blocked() -> bool:
    """True only for the committed terms-blocked outcome; anything else falls back to the blockers."""
    try:
        record = json.loads(T004_OUTCOME.read_text(encoding="utf-8"))
        return record.get("status") == "blocked" and record.get("reason") == TERMS_BLOCKED
    except (OSError, ValueError, AttributeError):
        return False


PROXY_DIR = ROOT / "scripts/harbor_t004"
PROXY_SCRIPT = PROXY_DIR / "credential_proxy.py"
PROXY_COMMAND = ("( read -rs BRAID_T004_TOKEN && export BRAID_T004_TOKEN && "
                 "python3 scripts/harbor_t004/credential_proxy.py --credential-env BRAID_T004_TOKEN )")


def _proxy():
    """The OD-3 (a) proxy module (owner, Q7, 2026-12-02); loaded from its file, never run here."""
    if "credential_proxy" not in sys.modules:
        import importlib.util
        spec = importlib.util.spec_from_file_location("credential_proxy", PROXY_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        sys.modules["credential_proxy"] = module
        spec.loader.exec_module(module)
    return sys.modules["credential_proxy"]


def proxy_config() -> dict:
    proxy = _proxy()
    return {"scriptSha256": file_sha256(PROXY_SCRIPT), "format": proxy.FORMAT, "defaults": proxy.DEFAULT.public(),
            "clientHost": f"{proxy.CLIENT_HOST}:{proxy.LISTEN_PORT}",
            "hardLimits": {"maxRequests": proxy.HARD_MAX_REQUESTS, "maxSeconds": proxy.HARD_MAX_SECONDS,
                           "maxRequestBytes": proxy.HARD_MAX_REQUEST_BYTES,
                           "maxResponseBytes": proxy.HARD_MAX_RESPONSE_BYTES,
                           "maxConcurrent": proxy.HARD_MAX_CONCURRENT},
            "credentialSources": ["env", "keychain"], "credentialHeader": "Authorization: Bearer",
            "target": proxy.TARGET.pattern, "browserHeaders": list(proxy.BROWSER_HEADERS),
            "dropRequestHeaders": sorted(proxy.DROP_REQUEST), "dropResponseHeaders": sorted(proxy.DROP_RESPONSE)}


def proxy_problems() -> List[str]:
    """Offline: the proxy's committed bounds hold and it listens where T006 probed (Q1)."""
    proxy = _proxy()
    problems = list(proxy.config_problems(proxy.DEFAULT))
    if (proxy.CLIENT_HOST, proxy.LISTEN_PORT) != (T006_CONTROL_HOST, T006_CONTROL_PORT):
        problems.append("the proxy endpoint is not the T006 control endpoint")
    return problems


def required_surfaces(route: str) -> tuple:
    if route == "host-proxy":
        return T004_SURFACES + T004_PROXY_SURFACES
    if route == "readonly-mount":
        return T004_SURFACES
    raise ValueError(f"route {route!r} is not OD-3 (a) or (b)")


def credential_findings(data: bytes) -> List[dict]:
    """Where credential material appears: pattern name and offset, never the matched value."""
    return [{"pattern": name, "offset": match.start()}
            for name, pattern in CREDENTIAL_PATTERNS for match in pattern.finditer(data)]


def scan_problems(route: str, scans) -> List[str]:
    """SC-002: every surface the route needs is scanned and holds no credential material."""
    try:
        required = required_surfaces(route)
    except ValueError as error:
        return [str(error)]
    if not isinstance(scans, dict):
        return ["scan results are not an object"]
    problems = [f"surface {s} is not an SC-002 surface of route {route}" for s in scans if s not in required]
    for surface in required:
        scan = scans.get(surface)
        if not isinstance(scan, dict) or scan.get("scanned") is not True:
            problems.append(f"required surface {surface} was not scanned")
        elif not isinstance(scan.get("findings"), list) or type(scan.get("bytes")) is not int \
                or scan["bytes"] <= 0:
            problems.append(f"surface {surface} has no findings list or no scanned byte count")
        elif scan["findings"]:
            problems.append(f"surface {surface} holds credential material: "
                            + ", ".join(sorted({f.get('pattern', '?') for f in scan['findings']})))
    return problems


def canary_problems(scans, planted) -> List[str]:
    """The planted synthetic canary must be found in each surface it was planted in."""
    problems = []
    for surface in planted:
        findings = (scans.get(surface) or {}).get("findings") or [] if isinstance(scans, dict) else []
        if not any(f.get("pattern") == "t004-canary" for f in findings):
            problems.append(f"canary planted in {surface} was not detected")
    return problems


def scanner_self_test() -> List[str]:
    """Offline negative control: a synthetic canary planted in every surface must be detected."""
    planted = required_surfaces("host-proxy")
    scans = {s: {"scanned": True, "bytes": 1, "findings": credential_findings(
        b"noise " + b"BRAID-T004-CANARY-" + sha256(s.encode()).hexdigest()[:32].encode() + b" noise")}
        for s in planted}
    return canary_problems(scans, planted)


def t004_config() -> dict:
    return {
        "routes": {r: list(required_surfaces(r)) for r in T005_ROUTES},
        "route": "host-proxy",
        "patterns": [{"name": n, "regex": p.pattern.decode()} for n, p in CREDENTIAL_PATTERNS],
        "image": image_config(),
        "proxy": proxy_config(),
    }


# --- records and run plans --------------------------------------------------------------------

RUN_PLANS = {
    "T006": {
        "command": ("python3 scripts/har_harbor_gates.py --gate T006 --run "
                    "--harbor ~/braid-harbor/t003-venv/bin/harbor --work ~/braid-harbor/t006"),
        "preconditions": [
            "T003 passed for the current pins (evidence/t003-runtime-pinning.json)",
            "--harbor is the T003 install: its venv python reports harbor 0.27.0",
            "the owner's go for T006 naming configSha256, scope (one probe job) and maximum runs (1) (OQ-7)",
            f"the verified image is built once in the same directory: {IMAGE_BUILD_COMMAND}",
            "Docker Desktop running; network access to downloads.claude.ai, api.anthropic.com and 1.1.1.1 "
            "on port 80 from the install phase",
            f"local port {T006_CONTROL_PORT} free (the control endpoint binds 127.0.0.1 only)",
            "~/braid-harbor/t006 does not exist",
        ],
        "writes": ["specs/084-harbor-evaluation-substrate/evidence/t006-network.json",
                   "~/braid-harbor/t006/ (task, probe config, Harbor job directory; outside the repository)"],
        "runs": ["docker image inspect of the verified image; the harbor version from its venv python",
                 "one Harbor job, one trial, with the probe agent: no model, no credential, no quota"],
        "maxRuns": 1,
    },
    "T005": {
        "command": "python3 scripts/har_harbor_gates.py --gate T005 --run --readings ~/braid-harbor/t005-readings.json",
        "preconditions": [
            "T003 and T006 passed for the current pins and T006 config",
            "the owner's go for T005 naming configSha256, scope (one gate run, no trial) and maximum runs (1)",
            "an opaque account label such as plan-1 (never an email) and the separate Harbor D2 cohort typed as "
            "{unitsUsed: 0, cohortWeeklyPercent: 0} (owner, 2026-12-02, evidence/owner-decisions-20261202.md)",
            "~/braid-harbor/t005-readings.json typed by the owner: {credentialAccount, cohort, pre, post}, where "
            "pre and post are {account, reading} and each reading is the operator-typed usage card "
            "(harness_quota format); the post reading is taken after the pre reading, and the command runs "
            "within five minutes of the pre reading",
        ],
        "writes": ["specs/084-harbor-evaluation-substrate/evidence/t005-cost.json (only the account label's "
                   "sha256, never the label)"],
        "runs": ["no container, no model call, no quota read: the owner types the readings; the gate checks "
                 "them and the stop controls offline"],
        "maxRuns": 1,
    },
    "T004": {
        "command": ("python3 scripts/har_harbor_gates.py --gate T004 --run --route host-proxy "
                    "--work ~/braid-harbor/t004"),
        "preconditions": ["T003, T006 and T005 passed",
                          "OD-3 (a), the host-side proxy (owner, Q7, 2026-12-02, "
                          "evidence/owner-decisions-20261202b.md)"] + list(T004_BLOCKERS),
        "writes": ["specs/084-harbor-evaluation-substrate/evidence/t004-credential.json"],
        "outcome": "blocked: terms-blocked, closed by the owner on 2026-12-02 (evidence/t004-outcome.json); "
                   "--run refuses and no authentication is attempted",
        "runs": ["refuses with terms-blocked while evidence/t004-outcome.json records the blocked outcome; "
                 "otherwise refuses until the blockers are recorded: the authentication step is not implemented "
                 "here",
                 f"the host-side proxy, started by the owner in its own terminal: {PROXY_COMMAND}"],
        "maxRuns": 1,
        "blockedOn": list(T004_BLOCKERS),
    },
}
GATE_LIMITS = {
    "T006": [
        "Probes are plain HTTP/1.0 requests on port 80 with a Host header, sent by bash /dev/tcp; one probe "
        "sends the allowed name to a denied address. TLS (SNI), IPv6, DNS exfiltration and UDP are not probed.",
        "A precondition failure (prior gate, offline check, Harbor version, image, busy port) refuses and "
        "records nothing; once the probe job has run, missing or inconclusive output fails the gate.",
        "The image check reads its labels, platform and environment; the binary hash was verified by the "
        "build (ADD --checksum and sha256sum -c), whose recipe hash is in this config.",
        "A denial is an absent HTTP response; each denied target answered in the public install phase of the "
        "same trial, so a denial is attributed to the policy, not to an outage.",
        "The control endpoint stands in for the OD-3 (a) proxy; the proxy's own upstream limit (provider API "
        "host only) is checked with the proxy under T004, not here.",
        "Harbor adds a model's inference host to restricted policies (add_inference_hosts); this probe job "
        "names no model, so a real job's allowlist is re-checked by T008.",
        "A pass shows enforcement on this machine at this time inside Docker Desktop's VM; it authorizes no job.",
    ],
    "T005": [
        "The account is bound by a gate-level envelope until the SPEC-065 re-qualification adds the field to "
        "the quota record (decision 16); harness_quota.py is read, not changed.",
        "No trial runs between the readings because T004 has not passed; the settle step checks the stop rules "
        "on real readings with no use in between.",
        "A live reading that stops the unit exits with code 3, writes no record and does not fail the gate: quota "
        "limits are not infeasibility (owner, 2026-12-02, evidence/owner-decisions-20261202b.md).",
        "The record keeps an unsalted sha256 of the account label; a label containing '@' refuses, but any "
        "guessable label (such as plan-1) can still be recovered from its hash.",
    ],
    "T004": [
        "The scan finds the listed patterns and the planted canary; credential material in another encoding is "
        "not detected.",
        "Closed as blocked on 2026-12-02 (terms-blocked, evidence/t004-outcome.json): --run refuses and no "
        "authentication is attempted. Only the offline scanner, the surface list and the proxy are frozen.",
        "The proxy's tests use a fake upstream on loopback; it has never forwarded to the provider. Whether the "
        "provider accepts the injected bearer token without an OAuth value in anthropic-beta, which the proxy "
        "does not add, is not known offline.",
        "How the Claude Code client in the container uses the proxy with no credential of its own is not settled: "
        "a placeholder in ANTHROPIC_AUTH_TOKEN or ANTHROPIC_API_KEY is refused by the T005 route check.",
        "The proxy scrubs the credential's exact, percent-encoded and JSON-escaped forms from responses; another "
        "encoding (such as base64) is not scrubbed, and an upstream body with a Content-Encoding is refused.",
        "It forwards only plain /v1/ paths (no percent-encoding, backslash, ';' or dot segment) with GET or POST; "
        "any further path or host needs a recorded owner decision.",
        "Any local process on the Mac can use the proxy while it runs: it has no client key. Browser requests "
        "(Origin or Sec-Fetch headers) are refused; only forwarded requests count against maxRequests and only "
        "policy refusals against maxRefused.",
        "Its lifetime is maxSeconds plus at most one request deadline for forwards in flight; header reading is "
        "bounded per read and by the connection cap, not by a total deadline.",
    ],
}


def scrub(value):
    """Home and repository paths written as ``~`` and ``.``, recursively, so records carry no user name."""
    if isinstance(value, str):
        return value.replace(str(ROOT), ".").replace(str(Path.home()), "~")
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return value


def _flatten(found: dict) -> List[str]:
    return [problem for problems in found.values() for problem in problems]


def gate_record(gate: str, commit: str, status: str, checks, config, **extra) -> dict:
    procedure, requirement = GATE_META[gate]
    return scrub({
        "format": FORMAT, "task": gate, "procedure": procedure, "requirement": requirement,
        "candidateCommit": commit, "status": status, "checks": checks,
        "config": config, "configSha256": canonical_sha256(config),
        "executionAuthorization": False, "limits": GATE_LIMITS[gate], **extra,
    })


def finish_record(gate: str, commit: str, checks, config, **extra) -> dict:
    """A final record; a failure names the later gates that do not run (OD-6)."""
    passed = all(c["outcome"] == "pass" for c in checks)
    record = gate_record(gate, commit, "passed" if passed else "failed", checks, config,
                         outcome="pass" if passed else "fail",
                         completedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"), **extra)
    if not passed:
        later = GATE_ORDER[GATE_ORDER.index(gate) + 1:]
        record["consequence"] = (f"{gate} failed: T007 closes the substrate as infeasible (OD-6); "
                                 f"{', '.join(later)} not run and no later phase starts.")
        record["laterGates"] = {g: "not-run" for g in later}
    return record


def offline_checks(gate: str, pins) -> dict:
    """The pure checks the plan runs on the committed inputs; all must hold before a run."""
    image = image_recipe_problems((IMAGE_DIR / "Dockerfile").read_text(encoding="utf-8"), pins)
    if gate == "T006":
        argv = harbor_argv("HARBOR", PLAN_WORK, "t006-NONCE", probe_dir="scripts/harbor_t006")
        return {"imageRecipe": image, "taskPolicy": task_policy_problems(T006_TASK),
                "harborArgv": harbor_argv_problems(argv)}
    if gate == "T005":
        return {"routes": [p for r in T005_ROUTE_CANDIDATES for p in route_problems(r)]}
    return {"imageRecipe": image, "scannerCanary": scanner_self_test(), "proxy": proxy_problems()}


def gate_plan(gate: str, pins, commit: str) -> dict:
    config = {"T006": t006_config, "T005": t005_config, "T004": t004_config}[gate]()
    plan = dict(RUN_PLANS[gate], terminal=OWNER_TERMINAL)
    return gate_record(gate, commit, "planned", [_check("run", "not-run", "dry run")], config, outcome=None,
                       offlineProblems=offline_checks(gate, pins), runPlan=plan,
                       gateOrder=list(GATE_ORDER))


def _refuse(message: str) -> int:
    print(f"REFUSED: {message}", file=sys.stderr)
    return 2


def _write(path: Path, record: dict) -> bool:
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        print(f"ERROR: record not written to {path}: {error}; the record follows", file=sys.stderr)
        print(text, file=sys.stderr)
        return False
    return True


def _head() -> str:
    return run_command(["git", "-C", str(ROOT), "rev-parse", "HEAD"], 30)


def _new_outside_dir(raw: str, flag: str):
    path = Path(os.path.expanduser(raw)).resolve()
    if path == ROOT or ROOT in path.parents:
        return None, f"{flag} {path} is inside the repository"
    if path.exists():
        return None, f"{flag} {path} already exists; choose a new directory"
    return path, ""


def _report(gate: str, evidence: Path, record: dict) -> int:
    if not _write(evidence, record):
        return 1
    print(f"{gate} {record['status']}: {evidence}")
    for check in record["checks"]:
        print(f"  {check['id']}: {check['outcome']} {check['reason']}".rstrip())
    return 0 if record["status"] == "passed" else 1


def main_gate(args, runner: Runner, pins, commit: str, evidence: Path, now, gate_evidence) -> int:
    """T006, T005 and T004: dry run writes the frozen plan; ``--run`` is the owner's step."""
    gate = args.gate
    if not args.run:
        record = gate_plan(gate, pins, commit)
        if not _write(evidence, record):
            return 1
        problems = [p for found in record["offlineProblems"].values() for p in found]
        for problem in problems:
            print(f"blocked: {problem}")
        print(f"planned record written to {evidence}")
        if gate == "T004" and t004_blocked():
            print(f"blocked: {TERMS_BLOCKED} (evidence/t004-outcome.json); the command below refuses")
        print(f"owner command ({record['runPlan']['terminal']}):\n  {record['runPlan']['command']}")
        return 1 if problems else 0
    if gate == "T004":
        if t004_blocked():
            return _refuse(f"{TERMS_BLOCKED}: T004 was closed as blocked on 2026-12-02 because the provider terms "
                           "are unresolved for proxied subscription use (evidence/t004-outcome.json); nothing run "
                           "or recorded")
        return _refuse("T004 is blocked on owner decisions, nothing run or recorded: " + "; ".join(T004_BLOCKERS))
    problems = pin_problems(pins)
    if problems:
        return _refuse("pins incomplete, nothing run or recorded: " + "; ".join(problems))
    try:
        if gate == "T006":
            record = _run_t006_command(args, runner, pins, commit, gate_evidence)
        elif gate == "T005":
            record = _run_t005_command(args, pins, commit, now, gate_evidence)
        else:
            return _refuse(f"no run for {gate}")
    except Refused as refused:
        return _refuse(f"preconditions not met, nothing recorded: {refused}")
    except QuotaStop as stop:
        print(f"QUOTA STOP: {stop}; nothing recorded, retry when the readings are within the D2 caps",
              file=sys.stderr)
        return 3
    return _report(gate, evidence, record)


def _run_t006_command(args, runner: Runner, pins, commit: str, gate_evidence) -> dict:
    if not args.harbor or not args.work:
        raise Refused("--gate T006 --run needs --harbor and --work")
    work, problem = _new_outside_dir(args.work, "--work")
    if problem:
        raise Refused(problem)
    harbor = os.path.expanduser(args.harbor)
    t006_preconditions(runner, pins, harbor, harbor_argv(harbor, work, "t006-check", os.environ), gate_evidence)
    try:
        endpoint = ControlEndpoint()
    except OSError as error:
        raise Refused(f"control endpoint port {T006_CONTROL_PORT}: {error}") from None
    work.mkdir(parents=True)
    return run_t006(runner, pins, harbor, work, commit, secrets.token_hex(16), endpoint, gate_evidence)


def _run_t005_command(args, pins, commit: str, now, gate_evidence) -> dict:
    if not args.readings:
        raise Refused("--gate T005 --run needs --readings")
    try:
        readings = json.loads(Path(os.path.expanduser(args.readings)).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refused(f"readings unreadable: {error}") from None
    return run_t005(readings, now or datetime.now(timezone.utc), commit, pins, gate_evidence)


def main(argv=None, runner: Runner = run_command, pins=None, commit: Optional[str] = None,
         now: Optional[datetime] = None, gate_evidence=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gate", choices=GATE_ORDER, default="T003", help="which gate (default T003)")
    parser.add_argument("--run", action="store_true", help="owner only: run the gate after the owner's go")
    parser.add_argument("--python", help="T003: interpreter for the isolated venv (Python >= 3.12)")
    parser.add_argument("--venv", help="T003: new directory outside the repository for Harbor")
    parser.add_argument("--harbor", help="T006: the harbor executable installed by T003")
    parser.add_argument("--work", help="T006: new directory outside the repository for the probe job")
    parser.add_argument("--readings", help="T005: the owner-typed readings file")
    parser.add_argument("--route", help="T004: OD-3 route (host-proxy or readonly-mount)")
    parser.add_argument("--evidence", help="record path (default: the gate's evidence file)")
    args = parser.parse_args(argv)
    pins = PINS if pins is None else pins
    gate_evidence = GATE_EVIDENCE if gate_evidence is None else gate_evidence
    evidence = Path(args.evidence) if args.evidence else Path(gate_evidence[args.gate])
    if evidence.exists():
        try:
            status = json.loads(evidence.read_text(encoding="utf-8")).get("status")
        except (OSError, ValueError, AttributeError):
            return _refuse(f"{evidence} is unreadable; not overwritten")
        if status != "planned":
            return _refuse(f"{evidence} already holds a final {status!r} record")
    if commit is None:
        try:
            commit = _head()
        except GateError as error:
            return _refuse(f"cannot read the candidate commit: {error}")
    if args.gate != "T003":
        return main_gate(args, runner, pins, commit, evidence, now, gate_evidence)
    if not args.run:
        record = planned_record(pins, commit)
        if not _write(evidence, record):
            return 1
        for adapter in record["outOfScope"]:
            print(f"out of scope: {adapter['name']} ({adapter['reason']})")
        for problem in record["pinProblems"]:
            print(f"blocked: {problem}")
        print(f"planned record written to {evidence}")
        return 1 if record["pinProblems"] else 0
    problems = pin_problems(pins)
    if problems:
        return _refuse("pins incomplete, nothing installed or recorded: " + "; ".join(problems))
    if not args.python or not args.venv:
        return _refuse("--run needs --python and --venv")
    venv, problem = _new_outside_dir(args.venv, "--venv")
    if problem:
        return _refuse(problem)
    return _report("T003", evidence, run_gate(runner, pins, args.python, venv, commit))


if __name__ == "__main__":
    sys.exit(main())
