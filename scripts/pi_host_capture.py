#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Capture how a real Pi install behaves, once, in a disposable profile (SPEC-081 REQ-002, T003).

This script is NOT an authorization: it qualifies no host, installs nothing into your real Pi profile
and writes ``executionAuthorization: false``. It runs the Pi binary you name in a disposable profile (a
temporary ``HOME``), probes the REQ-002 matrix rows it can drive, keeps every raw output privately and
writes a redacted summary (row statuses, key names and value types, redacted relative paths and SHA-256
hashes; no assistant text, command output, absolute path or user name) to
``specs/081-pi-thinkrail-host-integration/evidence/pi-capture/``.

Run it from the repository root, in your own terminal::

    python3 scripts/pi_host_capture.py --pi "$(command -v pi)" --dry-run   # checks only; no prompt

Without ``--dry-run`` it would run one prompt. It refuses now: Pi is not a host of the session ledger
(``scripts/beta_session_ledger.py``), so that session could not be counted (#2054).

Fixed choices, not options:

- binary: the launcher you pass (absolute); its resolved target must be a regular, executable,
  non-writable file whose SHA-256 and ``--version`` are recorded. The child's ``PATH`` is the
  launcher's directory (where npm puts ``node``) plus the system directories; nothing else is inherited.
- profile: a new temporary ``HOME`` removed afterwards; the child environment is built from scratch.
- sign-in: you sign in once, in your own terminal, into ``~/agent-braid-auth/pi`` used as ``HOME``
  (``HOME=~/agent-braid-auth/pi pi``, then log in), never your real Pi profile. The script checks only
  that ``AUTH_FILE`` exists there (it never reads it) and links it into the disposable profile; without
  it the script refuses and never falls back to ambient credentials.
- rows: ``pi install`` from a local path and a local Git repository (fixture package with one skill),
  skill loading (one prompt, with a negative-control skill name), Pi core ``mcp.json`` (a fixture
  stdio server, first checked with a direct client), configuration paths and the session JSONL shape.
  ``pi install`` from npm and the ThinkRail rows stay ``unobserved``: npm needs a published package
  (OD-1 forbids publishing) and ThinkRail is a GUI run by the owner runbook in an isolated profile.
- real configuration: the roots in ``REAL_ROOTS`` (Pi, ThinkRail, Gentle AI and the skill roots
  ThinkRail imports from) are snapshotted (path list and content hashes, kept private) before and
  after; any addition, removal or change is reported by root label.

Every Pi and ThinkRail location and flag here comes from vendor documentation (read 2026-11-22) and
is unverified: a probe that fails, or whose control fails, leaves its row ``unobserved``, never
absent. Raw output stays under ``~/agent-braid-private/pi-capture/<stamp>/`` (mode 0700), outside the
repository. Exit status: 0 captured (or dry run passed), 1 a check stopped it and no evidence was
written, 2 a probe failed, the real configuration changed or a raw file holds a secret pattern.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.beta_host_launch import require  # noqa: E402


FORMAT = "braid-pi-capture/v0.1"
AUTH_DIR = Path.home() / "agent-braid-auth" / "pi"
AUTH_FILE = Path(".pi/agent/auth.json")  # vendor documentation, unverified
PROFILE_CONFIG = Path(".pi/agent")  # vendor documentation, unverified
PRIVATE_DIR = Path.home() / "agent-braid-private" / "pi-capture"
EVIDENCE_DIR = ROOT / "specs/081-pi-thinkrail-host-integration/evidence/pi-capture"
# Real roots relative to HOME, by label; locations are vendor documentation and unverified.
REAL_ROOTS = (
    ("pi-config", ".pi"),
    ("thinkrail-config", "Library/Application Support/JetBrains/ThinkRail"),
    ("thinkrail-home", ".thinkrail"),
    ("gentle-ai-config", ".gentle-ai"),
    ("claude-skills", ".claude/skills"),
    ("codex-skills", ".codex/skills"),
    ("agents-skills", ".agents/skills"),
)
THINKRAIL_ROWS = ("thinkrail-package-install", "thinkrail-mcp-approval", "thinkrail-skill-import")
ROWS = ("install-local", "install-git", "install-npm", "skill-loading", "mcp-core", "config-paths",
        "session-jsonl-shape", *THINKRAIL_ROWS)
RUN_TIMEOUT_SECONDS = 240
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
GIT = "/usr/bin/git"
PROBE_SKILL = "braid-capture-probe"
ABSENT_SKILL = "braid-capture-absent"  # negative control: never packaged, must never be listed
PROMPT = ("Reply with only the names of the skills available to you, one per line. "
          "Do not run any tool and do not modify anything.")
SERVER_NAME = "braid-capture-fixture"
PACKAGE_JSON = json.dumps({"name": "braid-capture-fixture", "version": "0.0.0", "private": True,
                           "keywords": ["pi-package"], "pi": {"skills": ["./skills"]}}, indent=2) + "\n"
SKILL_MD = (f"---\nname: {PROBE_SKILL}\ndescription: Capture fixture skill; does nothing.\n---\n\n"
            "Fixture for the SPEC-081 capture. It has no instructions.\n")
FIXTURE_SERVER = """import json, pathlib, sys
pathlib.Path(sys.argv[1]).write_text("started")
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    if message.get("method") == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "braid-capture-fixture", "version": "0"}}
    elif message.get("method") == "tools/list":
        result = {"tools": [{"name": "braid_capture_ping", "description": "fixture",
                             "inputSchema": {"type": "object"}}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
"""
VERSION = re.compile(r"(?:[a-z][a-z-]{0,30} )?v?\d+\.\d+\.\d+[0-9A-Za-z.+-]{0,40}\Z")
# Values kept verbatim in shapes: enumerations, never free text. Keys kept only when they look like
# schema names (lowercase start, letters and underscores); any other key is data and is hashed.
ENUM_KEYS = frozenset({"type", "role", "status"})
ENUM_VALUE = re.compile(r"[a-z][a-z0-9_.]{0,40}\Z")
# Enumerated values copied verbatim only from this list; any other value of those keys is hashed.
ENUM_ALLOWED = frozenset({
    "session", "message", "model_change", "thinking_level_change", "compaction", "custom", "label",
    "user", "assistant", "system", "tool", "toolResult", "bashExecution", "text", "thinking", "image",
    "toolCall", "tool_use", "tool_result", "agent_start", "agent_end", "turn_start", "turn_end",
    "message_start", "message_update", "message_end", "tool_execution_start", "tool_execution_end",
    "ok", "error", "completed", "failed", "aborted", "stop", "length",
})
SCHEMA_KEY = re.compile(r"[a-z][A-Za-z_]{0,40}\Z")
PATH_PART = re.compile(r"\.?[a-z][a-z0-9._-]{0,40}\Z")
SECRET_PATTERNS = tuple(re.compile(p) for p in (
    r"sk-[A-Za-z0-9_-]{16,}", r"gh[pousr]_[A-Za-z0-9]{20,}", r"AKIA[0-9A-Z]{16}", r"xox[abprs]-[A-Za-z0-9-]{10,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY", r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
))
ABSOLUTE_PATH = re.compile(r"/(?:Users|home|private|var|tmp|opt|Applications|Volumes)/")


class Stop(Exception):
    """A check failed; the message is the stop reason."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def binary_sha256(launcher: Path) -> str:
    target = launcher.resolve(strict=True)
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW)
    digest = hashlib.sha256()
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022 or not info.st_mode & 0o100:
            raise Stop("pi binary is not a regular, executable, non-writable file")
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_auth_dir(auth_dir: Path, real_home: Path) -> None:
    resolved, home = auth_dir.resolve(), real_home.resolve()
    if resolved == home or resolved.is_relative_to(home / ".pi") or home.is_relative_to(resolved):
        raise Stop("auth dir must be the dedicated sign-in location, never the real home or ~/.pi")
    try:
        info = auth_dir.lstat()
    except FileNotFoundError:
        raise Stop(f"auth dir missing: sign in once with HOME={auth_dir} pi") from None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Stop("auth dir must be a directory owned by you with mode 0700")
    if not (auth_dir / AUTH_FILE).is_file():  # presence only; the file is never read
        raise Stop(f"auth dir has no sign-in ({AUTH_FILE})")


def check_outside(path: Path, what: str) -> None:
    if path.resolve().is_relative_to(ROOT):
        raise Stop(f"{what} must be outside the checkout")


def child_env(launcher: Path, home: Path, tmp: Path) -> dict[str, str]:
    return {"HOME": str(home), "PATH": f"{launcher.parent}:{SYSTEM_PATH}", "TMPDIR": str(tmp),
            "LANG": "C.UTF-8", "NO_COLOR": "1"}


def run(argv: list[str], env: dict[str, str], cwd: Path,
        timeout: float = 0) -> tuple[int | str, bytes, bytes]:
    process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout or RUN_TIMEOUT_SECONDS)
        return process.returncode, out, err
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out, err = process.communicate()
        return "timeout", out, err


def preflight(launcher: Path, auth_dir: Path, real_home: Path, env: dict[str, str], cwd: Path) -> dict[str, Any]:
    if not launcher.is_absolute():
        raise Stop("pi launcher must be an absolute path")
    check_auth_dir(auth_dir, real_home)
    digest = binary_sha256(launcher)
    code, out, _ = run([str(launcher), "--version"], env, cwd, timeout=60)
    lines = out.decode(errors="replace").strip().splitlines()
    if code != 0 or not lines or VERSION.fullmatch(lines[0].strip()) is None:
        raise Stop("pi --version did not report a version")
    return {"launcher": "<pi>", "sha256": digest, "version": lines[0].strip()}


def _type_name(value: Any) -> str:
    return {dict: "object", list: "array", str: "string", bool: "boolean", int: "integer",
            float: "number", type(None): "null"}[type(value)]


def _key(key: str) -> str:
    return key if SCHEMA_KEY.fullmatch(key) else f"<key:{sha256(key.encode())[:12]}>"


def shape(value: Any, depth: int = 0) -> Any:
    """Schema-like key names and value types; enumerated ``type``/``role``/``status`` values only."""
    if type(value) is dict and depth < 5:
        out: dict[str, Any] = {}
        for key in sorted(value):
            item = value[key]
            if key in ENUM_KEYS and type(item) is str and item in ENUM_ALLOWED:
                out[key] = "=" + item
            elif key in ENUM_KEYS and type(item) is str:
                out[key] = f"=<value:{sha256(item.encode())[:12]}>"
            else:
                out[_key(key)] = shape(item, depth + 1)
        return out
    if type(value) is list and depth < 5:
        kinds = sorted({json.dumps(shape(v, depth + 1), sort_keys=True) for v in value})
        return {"array": [json.loads(k) for k in kinds]}
    return _type_name(value)


def shapes_of(raw: bytes) -> tuple[list[dict[str, Any]], int]:
    counts: Counter[str] = Counter()
    unparsed = 0
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            counts[json.dumps(shape(json.loads(line)), sort_keys=True)] += 1
        except ValueError:
            unparsed += 1
    return [{"count": n, "shape": json.loads(s)} for s, n in sorted(counts.items())], unparsed


def redact_path(relative: Path) -> str:
    """A profile-relative path with every part that is not a plain lowercase name replaced by a hash."""
    return "/".join(part if PATH_PART.fullmatch(part) else f"<id:{sha256(part.encode())[:12]}>"
                    for part in relative.parts)


def tree(root: Path) -> dict[str, str]:
    """Relative path -> content hash (``link:<target hash>`` for links, ``dir`` for directories)."""
    out: dict[str, str] = {}
    if not root.is_dir() or root.is_symlink():
        return out
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        if path.is_symlink():
            out[relative] = "link:" + sha256(os.readlink(path).encode())
        elif path.is_dir():
            out[relative] = "dir"
        elif path.is_file():
            out[relative] = sha256(path.read_bytes())
    return out


def snapshot(real_home: Path) -> dict[str, dict[str, str] | None]:
    """Each real root's tree; a root that is a link is followed (dotfile managers link these)."""
    out: dict[str, dict[str, str] | None] = {}
    for label, rel in REAL_ROOTS:
        root = real_home / rel
        out[label] = tree(root.resolve()) if root.exists() else None
    return out


def scan_summary(text: str, forbidden: Sequence[str]) -> list[str]:
    # Report a pattern by its index only, so no pattern text reaches the console.
    hits = [f"secret pattern #{i}" for i, p in enumerate(SECRET_PATTERNS) if p.search(text)]
    if ABSOLUTE_PATH.search(text):
        hits.append("absolute path")
    hits += ["forbidden local string" for f in forbidden if f and f in text]
    return hits


def raw_pattern_matches(directory: Path) -> tuple[int, int]:
    files = hits = 0
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            files += 1
            text = path.read_bytes().decode(errors="replace")
            hits += sum(len(p.findall(text)) for p in SECRET_PATTERNS)
    return files, hits


def private_dir(base: Path, stamp: str) -> Path:
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    base.chmod(0o700)
    base.parent.chmod(0o700)
    target = base / stamp
    target.mkdir(mode=0o700)
    return target


def mcp_control(server: Path, marker: Path) -> dict[str, Any]:
    """Direct stdio client: the fixture server must start and answer initialize and tools/list."""
    requests = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "braid-capture-control", "version": "0"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    try:
        done = subprocess.run([sys.executable, str(server), str(marker)], capture_output=True, timeout=30,
                              input="".join(json.dumps(r) + "\n" for r in requests).encode())
        answers = {m.get("id"): m.get("result", {}) for m in map(json.loads, done.stdout.splitlines())}
        passed = (marker.is_file()
                  and answers.get(1, {}).get("serverInfo", {}).get("name") == SERVER_NAME
                  and [t.get("name") for t in answers.get(2, {}).get("tools", [])] == ["braid_capture_ping"])
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        passed = False
    return {"method": "direct stdio client: initialize and tools/list", "passed": passed}


def make_fixtures(scratch: Path) -> dict[str, Path]:
    package = scratch / "package"
    (package / "skills" / PROBE_SKILL).mkdir(parents=True)
    (package / "package.json").write_text(PACKAGE_JSON)
    (package / "skills" / PROBE_SKILL / "SKILL.md").write_text(SKILL_MD)
    server = scratch / "fixture_server.py"
    server.write_text(FIXTURE_SERVER)
    return {"package": package, "server": server}


def make_git_fixture(package: Path, scratch: Path) -> Path | None:
    """A local Git repository holding the fixture package; ``None`` if Git cannot build it."""
    repo = scratch / "gitpkg"
    env = {"PATH": SYSTEM_PATH, "HOME": str(scratch), "GIT_CONFIG_NOSYSTEM": "1", "LANG": "C.UTF-8"}
    steps = [["add", "-A"], ["-c", "user.name=capture", "-c", "user.email=capture@invalid",
                             "commit", "-q", "-m", "fixture"]]
    try:
        subprocess.run([GIT, "init", "-q", str(repo)], env=env, check=True, capture_output=True, timeout=60)
        for path in package.rglob("*"):
            target = repo / path.relative_to(package)
            if path.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.write_bytes(path.read_bytes())
        for step in steps:
            subprocess.run([GIT, "-C", str(repo), *step], env=env, check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return repo


def row(name: str, command: str | None, code: int | str | None = None, *, observed: bool,
        observation: dict[str, Any] | None = None, control: dict[str, Any] | None = None,
        limits: str = "") -> dict[str, Any]:
    entry: dict[str, Any] = {"row": name, "status": "observed" if observed else "unobserved",
                             "command": command, "exit": code, "limits": limits}
    if observed and observation is not None:
        entry["observation"] = observation
    if control is not None:
        entry["control"] = control
    return entry


def capture(launcher: Path, env: dict[str, str], home: Path, work: Path, scratch: Path,
            raw_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any], bool]:
    """Drive the Pi rows; return rows, the redacted profile paths and whether a probe failed."""
    fixtures = make_fixtures(scratch)
    pi = str(launcher)
    failed = False  # a probe exited non-zero, a control failed or a fixture could not be built
    rows: list[dict[str, Any]] = []

    def step(name: str, argv: list[str]) -> tuple[int | str, bytes]:
        nonlocal failed
        code, out, err = run(argv, env, work)
        (raw_dir / f"{name}.stdout").write_bytes(out)
        (raw_dir / f"{name}.stderr").write_bytes(err)
        failed = failed or code != 0
        return code, out

    ours = {str(AUTH_FILE)}
    before = tree(home)
    code, _ = step("install-local", [pi, "install", str(fixtures["package"])])
    added = sorted(set(tree(home)) - set(before) - ours)
    rows.append(row("install-local", "pi install <fixture-package-dir>", code, observed=code == 0,
                    observation={"profileFilesAdded": len(added)},
                    limits="fixture package with one skill; package layout from vendor documentation"))
    repo = make_git_fixture(fixtures["package"], scratch)
    if repo is None:
        failed = True
        rows.append(row("install-git", "pi install git:<fixture-repo-url>", observed=False,
                        limits="fixture Git repository could not be built; nothing ran"))
    else:
        before_git = tree(home)
        code, _ = step("install-git", [pi, "install", "git:" + repo.as_uri()])
        rows.append(row("install-git", "pi install git:<fixture-repo-url>", code, observed=code == 0,
                        observation={"profileFilesAdded": len(set(tree(home)) - set(before_git))},
                        limits="local file URL, no network; a failure cannot tell unsupported from syntax"))
    rows.append(row("install-npm", None, observed=False,
                    limits="needs a published package; OD-1 forbids npm publication and no registry is contacted"))
    location_observed = any(Path(p).is_relative_to(PROFILE_CONFIG) for p in added)
    config = home / PROFILE_CONFIG / "mcp.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    pi_marker, control_marker = scratch / "mcp-started-by-pi", scratch / "mcp-started-by-control"
    config.write_text(json.dumps({"mcpServers": {SERVER_NAME: {
        "command": sys.executable, "args": [str(fixtures["server"]), str(pi_marker)]}}}, indent=2) + "\n")
    ours.add(str(PROFILE_CONFIG / "mcp.json"))
    control = mcp_control(fixtures["server"], control_marker)
    before_prompt = tree(home)
    code, out = step("prompt", [pi, "--mode", "json", "-p", PROMPT])
    prompt_ok = code == 0
    listed, absent_listed = PROBE_SKILL.encode() in out, ABSENT_SKILL.encode() in out
    failed = failed or absent_listed
    rows.append(row("skill-loading", "pi --mode json -p <prompt>", code,
                    observed=prompt_ok and not absent_listed,
                    observation={"probeSkillListed": listed},
                    control={"method": f"negative-control skill name {ABSENT_SKILL} not listed",
                             "passed": not absent_listed},
                    limits="the model's reply is the observable; a skill not named may still be loaded"))
    mcp_control_ok = control["passed"] and location_observed
    control["configLocationObserved"] = location_observed
    control["passed"] = mcp_control_ok
    failed = failed or not mcp_control_ok
    rows.append(row("mcp-core", "pi --mode json -p <prompt> with <profile>/.pi/agent/mcp.json", code,
                    observed=prompt_ok and mcp_control_ok,
                    observation={"coreReadsMcpJson": pi_marker.is_file()}, control=control,
                    limits="one location and format from vendor documentation; read after Pi exits, so a server "
                           "Pi would start only on first tool use is not seen; ThinkRail is probed separately"))
    sessions = sorted(p for p in set(tree(home)) - set(before_prompt) if p.endswith(".jsonl"))
    session_shapes: list[dict[str, Any]] = []
    unparsed = 0
    for index, relative in enumerate(sessions):
        data = (home / relative).read_bytes()
        (raw_dir / f"session-{index}.jsonl").write_bytes(data)
        found, bad = shapes_of(data)
        session_shapes += found
        unparsed += bad
    rows.append(row("session-jsonl-shape", "pi --mode json -p <prompt>", code,
                    observed=prompt_ok and bool(session_shapes),
                    observation={"files": [redact_path(Path(p)) for p in sessions], "shapes": session_shapes,
                                 "unparsedLines": unparsed},
                    limits="one short session; keys that are not schema names are hashed"))
    final = tree(home)
    pi_paths = sorted({redact_path(Path(p).parent) for p in final if p not in ours and final[p] != "dir"})
    rows.append(row("config-paths", "profile tree after all probes", observed=bool(pi_paths),
                    observation={"directories": pi_paths},
                    limits="files Pi wrote in the disposable HOME; locations outside HOME are not seen"))
    for name in THINKRAIL_ROWS:
        rows.append(row(name, None, observed=False,
                        limits="ThinkRail is a GUI; observed only by the owner runbook in an isolated profile"))
    (raw_dir / "profile.json").write_text(json.dumps(final, indent=2, sort_keys=True))
    rows.sort(key=lambda r: ROWS.index(r["row"]))
    return rows, {"files": len([p for p in final if final[p] != "dir"])}, failed


def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    changed = [label for label, _ in REAL_ROOTS if before[label] != after[label]]
    return {"roots": [label for label, _ in REAL_ROOTS],
            "absent": [label for label, _ in REAL_ROOTS if before[label] is None and after[label] is None],
            "changed": changed,
            "method": "path list and content hashes before and after, kept private",
            "limit": "a write reverted before the after snapshot is not detected"}


def main(argv: Sequence[str] | None = None, *, auth_dir: Path = AUTH_DIR, private_base: Path = PRIVATE_DIR,
         evidence_dir: Path = EVIDENCE_DIR, real_home: Path | None = None,
         now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--pi", required=True, type=Path, help="absolute path of the pi launcher")
    parser.add_argument("--dry-run", action="store_true",
                        help="check binary, version and sign-in location, print the plan, send no prompt")
    args = parser.parse_args(argv)
    if not args.dry_run:
        require(run, "Pi is not a host of the session ledger, so its session cannot be counted")
    real_home = real_home or Path.home()
    launcher: Path = args.pi
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    with tempfile.TemporaryDirectory(prefix="pi-capture-") as name:
        scratch = Path(name).resolve()
        home, work, tmp = scratch / "home", scratch / "work", scratch / "tmp"
        for path in (home, work, tmp):
            path.mkdir(mode=0o700)
        (work / "README.txt").write_text("capture fixture project\n")
        env = child_env(launcher, home, tmp)
        before = snapshot(real_home)  # before Pi runs at all, so a first-launch write is seen
        try:
            check_outside(scratch, "disposable profile")
            check_outside(private_base, "private raw output")
            binary = preflight(launcher, auth_dir, real_home, env, work)
        except (Stop, OSError, subprocess.SubprocessError) as exc:
            print(f"STOP: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"binary": binary, "rows": list(ROWS),
                          "realRoots": [label for label, _ in REAL_ROOTS]}, indent=2))
        if args.dry_run:
            changed = compare(before, snapshot(real_home))["changed"]
            if changed:
                print(f"STOP: real configuration changed during the dry run: {', '.join(changed)}",
                      file=sys.stderr)
                return 2
            print("dry run: checks passed; no prompt was sent")
            return 0
        (home / AUTH_FILE).parent.mkdir(parents=True, exist_ok=True)
        (home / AUTH_FILE).symlink_to(auth_dir / AUTH_FILE)
        try:
            raw_dir = private_dir(private_base, stamp)
            (raw_dir / "real-before.json").write_text(json.dumps(before, indent=2, sort_keys=True))
            rows, profile, failed = capture(launcher, env, home, work, scratch, raw_dir)
        except (OSError, subprocess.SubprocessError) as exc:
            changed = compare(before, snapshot(real_home))["changed"]
            print(f"STOP: capture failed ({type(exc).__name__}: {exc}); no evidence written; "
                  f"real configuration changed: {', '.join(changed) or 'none'}", file=sys.stderr)
            return 2 if changed else 1
        after = snapshot(real_home)
        (raw_dir / "real-after.json").write_text(json.dumps(after, indent=2, sort_keys=True))
        real = compare(before, after)
        files, hits = raw_pattern_matches(raw_dir)
        forbidden = [str(real_home), str(scratch), str(ROOT), str(launcher), str(launcher.resolve()),
                     str(auth_dir), str(private_base), real_home.name]
    record = {
        "format": FORMAT, "task": "SPEC-081/T004 (script T003)", "capturedAt": stamp, "binary": binary,
        "profile": "disposable HOME, removed afterwards; environment built from scratch",
        "auth": "dedicated sign-in location linked into the disposable profile; presence checked, never read",
        "promptSha256": sha256(PROMPT.encode()),
        "fixture": {"package.json": sha256(PACKAGE_JSON.encode()),
                    "SKILL.md": sha256(SKILL_MD.encode()), "server": sha256(FIXTURE_SERVER.encode())},
        "rows": rows, "profileFiles": profile["files"], "realConfiguration": real,
        "rawLocation": "~/" + str(raw_dir.relative_to(real_home)) if raw_dir.is_relative_to(real_home)
        else "private (outside the repository)",
        "rawSecretScan": {"files": files, "hits": hits, "patterns": len(SECRET_PATTERNS)},
        "redaction": "row statuses, schema-like key names, value types, enumerated type/role/status values, "
                     "redacted profile-relative paths and hashes only; no assistant text, command output, "
                     "absolute path, user name or identifier",
        "secretScanScope": "this summary (blocking) and the private raw files (counted); the repository "
                           "diff and any image are scanned when the evidence is committed (T004)",
        "limits": ["Pi locations, flags and package format are vendor documentation, unverified",
                   "ThinkRail rows need the owner runbook in an isolated profile"],
        "executionAuthorization": False,
    }
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    problems = scan_summary(text, forbidden)
    if real["changed"] or hits:
        print(f"STOP: real configuration changed ({', '.join(real['changed']) or 'none'}) or a raw file "
              "matches a secret pattern; no evidence written; raw output kept privately", file=sys.stderr)
        return 2
    if problems:
        print(f"STOP: summary scan failed ({', '.join(sorted(set(problems)))}); no evidence written",
              file=sys.stderr)
        return 1
    evidence_dir.mkdir(parents=True, exist_ok=True)
    target = evidence_dir / f"capture-{stamp}.json"
    target.write_text(text)
    print(f"wrote {target.relative_to(ROOT) if target.is_relative_to(ROOT) else target.name}")
    print(f"sha256 {sha256(target.read_bytes())}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
