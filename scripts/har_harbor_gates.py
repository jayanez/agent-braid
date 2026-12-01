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
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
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


def main(argv=None, runner: Runner = run_command, pins=None, commit: Optional[str] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", action="store_true", help="owner only: install and pull (decision 7)")
    parser.add_argument("--python", help="interpreter for the isolated venv (Python >= 3.12)")
    parser.add_argument("--venv", help="new directory outside the repository for Harbor")
    parser.add_argument("--evidence", default=str(EVIDENCE))
    args = parser.parse_args(argv)
    pins = PINS if pins is None else pins
    evidence = Path(args.evidence)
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
    venv = Path(os.path.expanduser(args.venv)).resolve()
    if venv == ROOT or ROOT in venv.parents:
        return _refuse(f"--venv {venv} is inside the repository")
    if venv.exists():
        return _refuse(f"--venv {venv} already exists; choose a new directory")
    record = run_gate(runner, pins, args.python, venv, commit)
    if not _write(evidence, record):
        return 1
    print(f"T003 {record['status']}: {evidence}")
    for check in record["checks"]:
        print(f"  {check['id']}: {check['outcome']} {check['reason']}".rstrip())
    return 0 if record["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
