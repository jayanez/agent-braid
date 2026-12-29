#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Qualify one exact build of the native plugin and write one JSON record.

    python3 scripts/qualify_beta_candidate.py --version 0.1.0-alpha.10 --platform macos-arm64 --host claude-code \\
        --build DIR --build-sha256 DIGEST --source-archive FILE.tar.gz --second-build DIR \\
        --baseline DIR --baseline-sha256 DIGEST --host-executable /path/to/claude \\
        --work NEW_DIR --output NEW_FILE.json --candidate-run RUN_ID

The candidate is one artifact: ``agent-braid-plugin-ubuntu-24.04-VARIANT`` of the run of ``plugin-build.yml`` on the release
commit, where VARIANT says which notices companion it has: ``none``, ``inbox`` or ``full``, which this script reads from the build. It
has the runtimes of both platforms, and macOS and Linux are qualified on those bytes, given by the number of the run and the
digest; another digest fails ``build-digest`` and nothing else runs on it. Without ``--candidate-run`` the build is work in
progress, and the record says that it is not the candidate. The number of the run is what the caller says; the digest is checked.

The digest is the ``treeSha256`` that ``build_native_plugin.py`` prints. The baseline is the published ``0.1.0-alpha.9``:
the files of its tag. ``--host none`` checks the package without a host. The public tags are checked by ``check_public_tags.py``,
which uses the parts of this script. The installer and the false-safe corpus come from
``--source-archive``, the file that the builder writes beside the build. Its SHA-256 must be the one in the ``provenance.json`` of
the build, or ``build-digest`` fails and nothing is unpacked. The MCP calls are JSON-RPC lines over the real stdio of the installed
package. A baseline needs no source archive; one of a version up to 0.1.0-alpha.10 has it inside, and that one is compared too.

Isolation. Every command gets an environment made here: a new HOME, configuration and temporary directory below ``--work``,
no variable of the caller, no system Git configuration, and Git limited to local files. The marketplace address of the
installer is answered by a local repository with the two builds. OpenCode downloads an address of GitHub as an archive, without Git,
so it gets that repository by its ``file:`` address (``--marketplace`` of the installer). Nothing is read from or written to the profile of the user, except by
the host itself in the sessions below.
Claude Code asks for the Keychain also in a new HOME and for a command that needs no session, so on macOS every such command runs
under ``sandbox-exec`` without the Keychain and without connections to other machines; the system resolver can still look up a
name. Codex and OpenCode run under the same shield. The script must not run inside another sandbox, where the shield cannot be applied: it refuses. The sessions below run
without the shield, because the host needs its sign-in.

Results. Every check of ``CHECKS`` is in the record as ``pass``, ``fail`` or ``not-run``; the last two have a reason. A
check whose prerequisite did not pass is ``not-run``. Exit status: 0 when every check passed, 1 when one failed, 3 when none
failed and at least one was not run; 64 when the command was refused, or 2 when an argument has a wrong form, and then there is
no record. So 0 also needs the host sessions and the second build.

Hosts. ``--host-executable`` is the program of the host; nothing looks for one in PATH. That the host starts the server of the
installed plugin is asked in the way of each host, without a session and without a sign-in: ``claude mcp list``; for Codex, whose
``mcp list`` only shows the configuration, its ``app-server``, which lists the tools and gets no thread and no turn; for OpenCode
``opencode mcp list``, which starts a service in the background. That service gets a free port, because the usual one can belong to the OpenCode of the
user, and it is stopped after each use.

Host sessions, which are written for Claude Code only. The checks with ``needs: session`` start a model session. They run only with ``--run-host-sessions``. One complete
run spends exactly 4 sessions, one for each check, and repeats none; the plan has 12, for three runs. Each one is reserved in the
ledger of the plan (``beta_session_ledger.py``) before it starts, and none starts at the cap of the ledger, after the twelfth, or
while another session of the host is open. ``--list`` prints what a command would run and the sessions it would spend; it starts
and writes nothing.

The sessions use the route of the seeded measurement (``HostRoute`` of ``spec094_measure.py``): the host signs itself in from
the home of the account, no credential is read or copied, nothing is installed or set there, and no transcript is kept. The host
itself writes there what it writes at every start, for example one project entry in ``~/.claude.json``; the protocol of the
measurement has the list (section 4), and this script deletes nothing of it. All other data is below ``--work``, which must be outside that home and outside any project. ``--host-executable`` must be a copy of an official
release with the version of the installed host, and ``--preflight`` is the receipt of the preflight that confirmed the route. A
session that shows another plugin, server, tool, model or version than asked for is ended at its first event, and no other one
starts; the same holds when the model does not answer or the host changes. These checks are then ``not-run``: they say nothing about
the product. When a call of ``analyze-work`` comes back without the envelope of the server, the check keeps its result and no other
session starts either: the host may have answered in the place of the server, and it would do so again. One command at a time is the
duty of the caller: two that start at the same moment can both find the ledger free and the twelfth session unused.
On Linux the host needs its own sign-in on that machine; without one the four checks are ``not-run``.
The route takes no MCP server from a plugin, so the session gets the server that the package declares by ``--mcp-config``. That the
host itself starts the server of the installed plugin is what ``host-connection`` checks.

Fixed before the first run. A long call is one that takes at least 10 s alone. The analysis itself is fast, so its connection
gets a ``git`` that waits before it runs the real one: the length of the call is the same on every machine. Eight of them do not all fit in the 30 s that a
call waits for its turn, so ``parallel-8-long`` asks for what the server promises: each call is answered within 60 s, the
default limit of the MCP TypeScript SDK, with a result or with the refusal ``admission-busy``; at least one has its result, and
each refused call gives its result when it is sent again. The record has the seconds of each answer. It shows the documented
limit of the queue. The condition of the pilot that eight parallel calls all answer is claimed from ``parallel-8``, which accepts
no refusal.

Data. The update and the rollback compare the data twice: after the change of version, when it must be identical, and after the
version now in place was used in every workspace. OpenCode itself starts the server while it follows the branch, and the server counts its start:
there the first comparison is the second one, with no new results. In that second one every earlier path has the same mode and content, the only new paths are
whole directories of new results, and the telemetry database, the one file that use changes, has no counter that went down
and no row that is gone, in any of its tables.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import queue
import re
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
from typing import Any, NoReturn
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_braid import host_registry  # noqa: E402
from agent_braid.plugin_package import file_hash, inventory  # noqa: E402
from scripts import check_notices_release as notices, reproduce_native_plugin as reproduce, spec094_measure as measure  # noqa: E402
from scripts.beta_session_ledger import Ledger, LedgerRefusal  # noqa: E402

SCHEMA = "agent-braid-beta-qualification/v1"
NO_HOST = "none"
PLATFORMS = {"macos-arm64": ("Darwin", "arm64"), "linux-x86_64": ("Linux", "x86_64")}
MARKETPLACE = "https://github.com/jayanez/agent-braid.git"  # the default of install.sh
BRANCH = "plugin-dist"
PLUGIN = "agent-braid@agent-braid"
SUBDIRECTORY = "::path:plugins/agent-braid"  # of the marketplace, in a source of OpenCode
CANDIDATE_WORKFLOW = "plugin-build.yml"
CANDIDATE_ARTIFACT = "agent-braid-plugin-ubuntu-24.04"  # and "-" with the variant
TOOLS = ["analyze", "analyze-work", "plugin-status", "prepare", "workspaces"]
COUNTERS = "metrics.sqlite3"  # local telemetry: the only file that using a version may change
RESULT = re.compile(r".*/results/[0-9a-f]{32}/[^/]+")  # one analysis or run of one workspace
LONG_SECONDS = 10
SERVICE_SECONDS = 90  # for the service of OpenCode, which loads its plugins after it answers
CLIENT_LIMIT_SECONDS = 60
PLANNED_SESSIONS = 12  # section 12 of the protocol of the measurement: three runs with 4 sessions
PASS, FAIL, NOT_RUN = "pass", "fail", "not-run"
NO_ENVELOPE = {"status": "without a result"}  # of a call that the server did not answer, or whose answer the host cut or replaced
SHIELD = """(version 1)
(allow default)
(deny process-exec (literal "/usr/bin/security"))
(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc"))
(deny file-read* file-write* (regex #"/Library/Keychains/"))
(deny network-outbound (remote ip "*:*"))
(allow network-outbound (remote ip "localhost:*"))
"""
NO_RECOVERY = ("No recovery of a real run was tried after the deletion of the version directory, nor an execution: both need the "
               "grant of an operator, and this script issues none.")
EXIT = {"passed": 0, "failed": 1, "incomplete": 3}
EXIT_REFUSED = 64

# Check -> (what it needs, what it says when it passes). ``host``: a host command, no session. ``session``: a model session.
CHECKS = {
    "build-digest": ("build", "The build has the given digest and version, a clean source and the runtime of this platform"),
    "build-identical": ("build", "A second build of the same source has the same digest"),
    "baseline-digest": ("build", "The published baseline has the given digest and version"),
    "installer-fresh": ("host", "The release installer installs the exact build by its tag in a new profile"),
    "doctor-unregistered": ("build", "doctor verifies the package and asks for a registration"),
    "register-one-step": ("build", "One command registers a repository with its worktrees, asks first and gives no authority"),
    "doctor-registered": ("build", "doctor gives the verdict ok after the registration"),
    "plugin-status": ("build", "Over stdio the server names its version, the five tools and the registered workspace"),
    "host-connection": ("host", "The host starts the server of the installed plugin and reports it as connected"),
    "analysis-aim": ("build", "kind aim: a conflict and an independent pair have their class"),
    "analysis-git": ("build", "kind git: commits and registered worktrees have their class"),
    "analysis-units": ("build", "kind units: a conflict has its class and separate units are never called independent"),
    "false-safe-corpus": ("build", "The false-safe corpus on the installed package gives 0 and no mismatch"),
    "parallel-8": ("build", "Eight parallel calls on one connection all give their own result (the condition of the pilot)"),
    "long-call": ("build", f"A call that takes {LONG_SECONDS} s or more gives its result"),
    "parallel-8-long": ("build", "The limit of the queue is the documented one: of eight parallel long calls at least one gives its "
                                 "result, and a refused one gives it when sent again"),
    "version-dir-deleted": ("build", "Status and the three kinds answer after the version directory is deleted"),
    "version-dir-deleted-recover": ("build", "prepare and status answer, and recover without a grant is refused, after that deletion"),
    "reinstall-after-deletion": ("host", "The plugin works again after the host reinstalls it, with the same data"),
    "delete-data": ("build", "delete-data shows, refuses a foreign file, deletes all data and leaves the repositories"),
    "update-keeps-data": ("build", "The update from the baseline, and the use of the new version after it, keep all the data"),
    "installer-update-tag": ("host", "After the steps to another tag the host has only the new one, with the files of the build"),
    "installer-update-branch": ("host", "The update of the host follows plugin-dist to the new version, and its use keeps all the data"),
    "rollback-keeps-data": ("build", "The rollback to the baseline, and the use of the baseline after it, keep all the data"),
    "installer-rollback": ("host", "After the same steps back the host has only the tag of the baseline, with its files"),
    "uninstall-keeps-data": ("host", "The host removes the plugin and leaves every data file identical"),
    "session-explicit-analysis": ("session", "A model session that is asked for one analysis gets its class"),
    "session-parallel-8": ("session", "A model session that is asked for eight calls at once gets eight results"),
    "session-long-call": ("session", f"The host waits for a call that takes {LONG_SECONDS} s or more"),
    "session-version-dir-deleted": ("session", "A session keeps its answers after the version directory is deleted"),
}


class Refused(ValueError):
    """The command cannot start: no check ran and no record is written."""


class CheckFailed(Exception):
    """The product did not do what a check asks for."""


class CheckNotRun(Exception):
    """A check could not be carried out; it says nothing about the product."""


def need(condition: object, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


# ----------------------------------------------------------------------------
# The record
# ----------------------------------------------------------------------------
class Record:
    """The result of every check, each written once."""

    def __init__(self, checks: dict[str, tuple[str, str]] = CHECKS) -> None:
        self.checks = checks
        self.results: dict[str, dict] = {}
        self.hidden: list[tuple[str, str]] = []  # (local path, what the record says instead)

    def put(self, name: str, result: str, reason: str | None = None, detail: Any = None, seconds: float = 0.0) -> None:
        if name not in self.checks or name in self.results:
            raise RuntimeError(f"check {name} is unknown or already has a result")
        self.results[name] = {"id": name, "needs": self.checks[name][0], "says": self.checks[name][1], "result": result,
                              "reason": reason, "seconds": round(seconds, 1), "detail": detail}

    def passed(self, name: str) -> bool:
        return self.results.get(name, {}).get("result") == PASS

    def run(self, name: str, action: Callable[[], Any], after: tuple[str, ...] = ()) -> bool:
        """Carry out one check. Anything it raises is its result, so the next check still runs."""
        missing = [other for other in after if not self.passed(other)]
        if missing:
            self.put(name, NOT_RUN, f"prerequisite without a pass: {', '.join(missing)}")
            return False
        start, result, reason, detail = time.monotonic(), PASS, None, None
        try:
            detail = action()
        except CheckNotRun as exc:
            result, reason = NOT_RUN, str(exc)
        except Exception as exc:  # noqa: BLE001 - a check that breaks is a failed check, never a missing one
            result, reason = FAIL, str(exc) if isinstance(exc, CheckFailed) else f"{type(exc).__name__}: {exc}"
        self.put(name, result, reason, detail, time.monotonic() - start)
        print(f"{result:8}{name}{': ' + self.hide(reason) if reason else ''}", file=sys.stderr, flush=True)
        return result == PASS

    def hide(self, text: str) -> str:
        for path, label in self.hidden:
            text = text.replace(path, label)
        return text

    def finish(self) -> dict:
        """Counts and status. A check that nobody reached is written down as not run."""
        for name in self.checks:
            if name not in self.results:
                self.put(name, NOT_RUN, "not reached")
        checks = [self.results[name] for name in self.checks]
        counts = {result: sum(check["result"] == result for check in checks) for result in (PASS, FAIL, NOT_RUN)}
        status = "failed" if counts[FAIL] else "incomplete" if counts[NOT_RUN] else "passed"
        return {"status": status, "exitCode": EXIT[status], "counts": counts,
                "failed": [check["id"] for check in checks if check["result"] == FAIL],
                "notRun": [check["id"] for check in checks if check["result"] == NOT_RUN], "checks": checks}


# ----------------------------------------------------------------------------
# Builds and the local marketplace
# ----------------------------------------------------------------------------
def tree_digest(root: Path) -> str:
    """The ``treeSha256`` of build_native_plugin.py; a test keeps the two equal."""
    return hashlib.sha256(json.dumps(inventory(root), sort_keys=True).encode()).hexdigest()


def plugin_of(build: Path) -> Path:
    return build / "plugins/agent-braid"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def check_build(build: Path, digest: str, version: str, platform_name: str, *, source_archive: Path | None = None) -> dict:
    """The build itself, with its source archive, or the baseline, without one."""
    candidate = source_archive is not None
    found = tree_digest(build)
    need(found == digest, f"the digest is {found}, not the given one")
    plugin = plugin_of(build)
    provenance = read_json(plugin / "provenance.json")
    versions = {provenance["version"], read_json(plugin / "package-inventory.json")["version"],
                read_json(plugin / "plugin.json")["version"], read_json(plugin / ".claude-plugin/plugin.json")["version"],
                read_json(build / ".claude-plugin/marketplace.json")["plugins"][0]["version"]}
    need(versions == {version}, f"the build says version {', '.join(sorted(versions))}")
    need(provenance["sourceDirty"] is False, "the build comes from a source with uncommitted changes")
    source = provenance["correspondingSource"]
    archive = source_archive or (build / source["path"] if "path" in source else None)
    need(archive is None or file_hash(archive) == source["sha256"], "the source archive differs from its record")
    need((plugin / "runtime" / platform_name / "bin/python3.12").is_file(), f"there is no runtime for {platform_name}")
    if candidate:
        need(not (build / "sources").exists(), "it has the source archive inside")
        need(source["url"] in (plugin / "README.md").read_text(encoding="utf-8"), "its README does not say where the source is")
        copies = [path.relative_to(plugin).as_posix() for pattern in ("bin/python", "bin/python3", "lib/libpython3*")
                  for path in plugin.glob(f"runtime/*/{pattern}")]
        need(not copies, f"it has other copies of the interpreter: {', '.join(sorted(copies))}")
        need(not (plugin / "ENGINEERING-ONLY.json").exists(), "it is an engineering-only build")
        need(not (plugin / "skills/harness").exists(), "it has the harness skill, which no default build carries")
        need(not (plugin / "hooks").exists(), "it has hooks, which the main plugin never installs")
    companion = build / "plugins" / notices.COMPANION
    # By the registered hooks only: scripts/check_notices_release.py checks the rest of the companion.
    variant = notices.variant_of(companion) if candidate and companion.exists() else "none" if candidate else None
    return {"treeSha256": found, "variant": variant, "version": version, "sourceCommit": provenance["sourceCommit"],
            "packageInventorySha256": file_hash(plugin / "package-inventory.json"),
            "files": len(read_json(plugin / "package-inventory.json")["files"]),
            "bytes": sum(path.stat().st_size for path in build.rglob("*") if path.is_file())}


def unpack_source(archive: Path, destination: Path) -> Path:
    destination.mkdir()
    with tarfile.open(archive, "r:gz") as stream:
        stream.extractall(destination, filter="data")
    return destination


def base_environment(home: Path, temporary: Path, tools: Path) -> dict[str, str]:
    """Everything a command gets. Nothing comes from the caller, so no credential, GIT_* or host variable does either."""
    return {"HOME": str(home), "TMPDIR": str(temporary), "PATH": f"{tools}:/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8",
            "CLAUDE_CONFIG_DIR": str(home / ".claude"), "DISABLE_AUTOUPDATER": "1",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file"}


def place_host(executable: Path, tools: Path, name: str = "claude", shield: str = SHIELD) -> None:
    """The host command that every check without a session uses."""
    command = tools / name
    if sys.platform != "darwin":
        command.symlink_to(executable)
        return
    profile = tools / "host.sb"
    profile.write_text(shield, encoding="utf-8")
    command.write_text(f'#!/bin/sh\nexec /usr/bin/sandbox-exec -f {shlex.quote(str(profile))} {shlex.quote(str(executable))} "$@"\n',
                       encoding="utf-8")
    command.chmod(0o755)
    try:
        probe = subprocess.run(["/usr/bin/sandbox-exec", "-f", str(profile), "/usr/bin/true"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"the Keychain shield cannot be tried here: {type(exc).__name__}") from exc
    if probe.returncode:
        raise Refused(f"the Keychain shield cannot be applied here, for example inside another sandbox: {probe.stderr.strip()[-200:]}")


class Market:
    """The local repository that answers for the marketplace address: one commit and tag for each build."""

    def __init__(self, path: Path, env: dict[str, str]) -> None:
        self.path, self.env = path, env
        self.git("init", "-q", "--bare", "-b", BRANCH, str(path), where=False)

    def git(self, *arguments: str, where: bool = True) -> str:
        done = subprocess.run(["git", *(["--git-dir", str(self.path)] if where else []), "-c", "user.name=Qualification",
                               "-c", "user.email=qualification@example.invalid", *arguments],
                              env=self.env, capture_output=True, text=True, timeout=600)
        if done.returncode:
            raise RuntimeError(f"git {arguments[0]} failed: {done.stderr[-500:]}")
        return done.stdout.strip()

    def publish(self, build: Path, version: str, *, move_branch: bool) -> None:
        self.git("read-tree", "--empty")
        self.git("--work-tree", str(build), "add", "-A", "-f", ".")
        tree = self.git("write-tree")
        parents = [] if move_branch else ["-p", self.git("rev-parse", BRANCH)]
        commit = self.git("commit-tree", tree, *parents, "-m", f"Agent Braid {version}")
        self.git("tag", tag_of(version), commit)
        if move_branch:
            self.git("update-ref", f"refs/heads/{BRANCH}", commit)

    def follow(self, version: str) -> None:
        self.git("update-ref", f"refs/heads/{BRANCH}", self.git("rev-parse", f"{tag_of(version)}^{{commit}}"))


def tag_of(version: str) -> str:
    return f"agent-braid--v{version}"


# ----------------------------------------------------------------------------
# One isolated profile
# ----------------------------------------------------------------------------
class Profile:
    """A home of its own, with fixture repositories, and the commands that run in it."""

    def __init__(self, root: Path, tools: Path, market: Path | None = None) -> None:
        self.root, self.home, self.projects = root, root / "home", root / "home/projects"
        for path in (root, self.home, root / "tmp", self.projects):
            path.mkdir(mode=0o700)
        self.env = base_environment(self.home, root / "tmp", tools)
        lines = ["[user]", "\tname = Qualification", "\temail = qualification@example.invalid"]
        if market:
            lines += [f'[url "file://{market}"]', f"\tinsteadOf = {MARKETPLACE}"]
        (self.home / ".gitconfig").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.data = self.home / ("Library/Application Support/AgentBraid" if sys.platform == "darwin"
                                 else ".local/share/agent-braid")

    def command(self, *argv: object, cwd: Path | None = None, answer: str = "", accept: tuple[int, ...] = (0,),
                timeout: float = 900) -> subprocess.CompletedProcess:
        words = [str(word) for word in argv]
        done = subprocess.run(words, env=self.env, cwd=cwd or self.home, input=answer, capture_output=True, text=True,
                              timeout=timeout)
        shown = " ".join([Path(words[0]).name, *words[1:4]])
        need(done.returncode in accept, f"'{shown}' ended with {done.returncode}: {(done.stderr or done.stdout)[-700:].strip()}")
        return done

    def plugin(self, package: Path, *arguments: object, **options: Any) -> dict:
        return json.loads(self.command(package / "launch", "plugin", *arguments, **options).stdout)

    def git(self, repo: Path, *arguments: str) -> str:
        return self.command("git", "-C", repo, *arguments).stdout.strip()

    def state(self) -> dict[str, list]:
        """Every data path of Agent Braid with its mode and, for a file, its digest; for the telemetry database also its counters."""
        found: dict[str, list] = {}
        for root in dict.fromkeys((self.data, self.home / ".local/share/agent-braid")):
            for path in [root, *sorted(root.rglob("*"))] if root.exists() else []:
                found[str(path.relative_to(self.home))] = [oct(path.lstat().st_mode & 0o7777),
                                                           file_hash(path) if path.is_file() else "directory"]
                if path.name == COUNTERS:
                    found[str(path.relative_to(self.home))].append(counters(path))
        return found

    def repository(self, name: str) -> Path:
        """main, with ``left`` and ``right`` that change the same file and ``apart`` that changes another one."""
        repo = self.projects / name
        self.command("git", "init", "-q", "-b", "main", repo)
        (repo / "shared.txt").write_text("base\n", encoding="utf-8")
        (repo / "other.txt").write_text("base\n", encoding="utf-8")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-q", "-m", "base")
        for branch, file in (("left", "shared.txt"), ("right", "shared.txt"), ("apart", "other.txt")):
            self.git(repo, "switch", "-q", "-c", branch, "main")
            (repo / file).write_text(f"{branch}\n", encoding="utf-8")
            self.git(repo, "commit", "-q", "-am", branch)
        self.git(repo, "switch", "-q", "main")
        return repo

    def worktrees(self, repo: Path) -> list[Path]:
        """Two worktrees beside the repository with an uncommitted change of the same file."""
        paths = [repo.with_name(f"{repo.name}-{name}") for name in ("one", "two")]
        for path in paths:
            self.git(repo, "worktree", "add", "-q", "--detach", str(path), "main")
            (path / "shared.txt").write_text(f"{path.name}\n", encoding="utf-8")
        return paths


def counters(database: Path) -> dict[str, int]:
    """The number of each row of ``cells`` and ``losses``, and 1 for a row of any other table: exports made, imported or not yet delivered."""
    found = {}
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    try:
        for table, in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            for row in connection.execute(f'SELECT * FROM "{table}"'):
                *key, count = row if table in ("cells", "losses") else (*row, 1)
                found[json.dumps([table, *key], default=bytes.hex)] = count
    finally:
        connection.close()
    return found


def difference(before: dict, after: dict) -> str:
    names = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    return f"{len(names)} data paths differ: {', '.join(names[:5])}"


def same_state(before: dict, after: dict) -> dict:
    need(before == after, difference(before, after))
    return {"dataPaths": len(before), "dataSha256": hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()}


def kept_state(before: dict, after: dict, analyses: int) -> dict:
    """The data after a version was used: all of ``before``, and besides it one whole directory of results in each workspace used."""
    grown = 0
    for name, (mode, content, *counts) in before.items():
        need(name in after, f"{name} is gone; {difference(before, after)}")
        need(after[name][0] == mode, f"{name} has another mode")
        if counts:
            need(all(after[name][2].get(key, -1) >= count for key, count in counts[0].items()), f"a counter of {name} went down or a row is gone")
            grown += after[name][1] != content
        else:
            need(after[name][1] == content, f"{name} has another content")
    new = after.keys() - before.keys()
    first = [name for name in new if str(Path(name).parent) not in new]  # the top of each new tree, a new data root included
    foreign = sorted(name for name in first if after[name][1] != "directory" or not RESULT.fullmatch(name))
    need(not foreign, f"new paths that are not results: {', '.join(foreign[:5])}")
    places = {str(Path(name).parent) for name in first}  # the workspaces; each one had one analysis
    need(len(first) == len(places) == analyses, f"{len(first)} new results in {len(places)} workspaces after {analyses} analyses")
    return {"keptPaths": len(before), "grownFiles": grown, "newResults": len(first)}


# ----------------------------------------------------------------------------
# The two ways to put a version in place
# ----------------------------------------------------------------------------
class PackageOnly:
    """No host: a version is a directory, and an update writes the new one and removes the old one."""

    route = "package without a host"

    def __init__(self, profile: Profile, builds: dict[str, Path]) -> None:
        self.profile, self.builds = profile, builds
        self.cache = profile.root / "cache"

    def place(self, version: str) -> Path:
        target = self.cache / version
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(plugin_of(self.builds[version]), target, symlinks=True)
        for other in self.cache.iterdir():
            if other != target:
                shutil.rmtree(other)
        return target

    change = restore = place


class NativeHost:
    """The release installer and the native commands of one host. No command here starts a session.

    ``market`` is the local repository of the versions; without one the host uses the public address."""

    route: str
    program: str  # the name of the host command, which is also the one that the installer has for the host
    ENVIRONMENT: dict[str, str] = {}
    follow_starts_server = False  # ``follow`` and ``confirmed`` start the server of the plugin, which counts its start
    no_reinstallation = ""  # why the commands of the host cannot put a deleted package back

    def __init__(self, profile: Profile, builds: dict[str, Path], installer: Path, market: Path | None = None) -> None:
        self.profile, self.builds, self.installer, self.market = profile, builds, installer, market
        profile.env.update(self.ENVIRONMENT)

    def host(self, *arguments: object) -> str:
        return self.profile.command(self.program, *arguments).stdout

    def install(self, version: str | None) -> None:
        self.profile.command("/bin/sh", self.installer, "--host", self.program, *(["--ref", tag_of(version)] if version else []))

    def has_files(self, path: Path, version: str) -> bool:
        given = plugin_of(self.builds[version])
        return (inventory(path, allow_host_markers=True) == inventory(given)
                and file_hash(path / "package-inventory.json") == file_hash(given / "package-inventory.json"))

    def checked(self, path: Path, version: str) -> Path:
        need(path.is_relative_to(self.profile.home), "the plugin is installed outside the isolated home")
        need(self.has_files(path, version), "the files of the installed package are not the ones of the given build")
        return path

    def rows(self) -> list:
        """What the host has of this plugin."""
        raise NotImplementedError

    def installed(self, version: str) -> Path:
        raise NotImplementedError

    def confirmed(self, version: str) -> Path:
        """``installed``, and what else the host can say about the version that it uses."""
        return self.installed(version)

    def place(self, version: str) -> Path:
        self.install(version)
        return self.installed(version)

    def change(self, version: str) -> Path:
        """Another tag: the host keeps the source of a marketplace that it already has, so that one goes first."""
        self.host("plugin", "marketplace", "remove", "agent-braid")
        return self.place(version)

    def restore(self, version: str) -> Path:
        """The reinstallation that doctor names."""
        raise NotImplementedError

    def follow(self) -> None:
        """The update of an installation that follows the branch: the installer runs again."""
        self.install(None)

    def uninstall(self) -> None:
        raise NotImplementedError

    def connection(self, package: Path) -> dict:
        """The host starts the server of the installed plugin."""
        raise NotImplementedError


class ClaudeCode(NativeHost):
    route = "claude-code"
    program = "claude"

    def rows(self) -> list[dict]:
        return [row for row in json.loads(self.host("plugin", "list", "--json")) if row["id"] == PLUGIN]

    def installed(self, version: str) -> Path:
        rows = self.rows()
        need(len(rows) == 1 and rows[0]["version"] == version, f"the host has {[row['version'] for row in rows]}, not {version}")
        return self.checked(Path(rows[0]["installPath"]), version)

    def restore(self, version: str) -> Path:
        self.uninstall()
        self.host("plugin", "install", PLUGIN, "--scope", "user")
        return self.installed(version)

    def uninstall(self) -> None:
        self.host("plugin", "uninstall", PLUGIN, "--scope", "user")

    def connection(self, package: Path) -> dict:
        lines = [line for line in self.host("mcp", "list").splitlines() if "plugin:agent-braid:" in line]
        need(len(lines) == 1 and "Connected" in lines[0], f"the host says: {lines or 'no server of this plugin'}")
        return {"connected": True}


class Codex(NativeHost):
    route = "codex"
    program = "codex"

    def servers(self) -> list[Path]:
        """The packages whose server Codex would start. It can have one that ``plugin list`` no longer shows."""
        return [Path(row["transport"]["command"]).parent for row in json.loads(self.host("mcp", "list", "--json"))
                if row["name"] == "agent-braid"]

    def rows(self) -> list:
        listed = [row["version"] for row in json.loads(self.host("plugin", "list", "--json"))["installed"] if row["pluginId"] == PLUGIN]
        return listed or self.servers()

    def installed(self, version: str) -> Path:
        rows, servers = self.rows(), self.servers()
        need(rows == [version] and len(servers) == 1, f"the host has {[str(row) for row in rows]} and {len(servers)} servers, not {version}")
        return self.checked(servers[0], version)

    def restore(self, version: str) -> Path:
        self.uninstall()
        self.host("plugin", "add", PLUGIN)
        return self.installed(version)

    def uninstall(self) -> None:
        self.host("plugin", "remove", PLUGIN)

    def connection(self, package: Path) -> dict:
        found = asyncio.run(reproduce.codex_inventory(Path(self.profile.env["PATH"].partition(":")[0], self.program),
                                                      self.profile.env, self.profile.home, package))
        return {"connected": True, "tools": sorted(found["mcpServer"]["tools"]), "skills": len(found["skills"])}


class OpenCode(NativeHost):
    route = "opencode"
    program = "opencode"
    # The second one: without it the host also reads .opencode in every directory above the current one.
    ENVIRONMENT = {"OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_CONFIG_PROJECT_DISABLE": "1"}
    follow_starts_server = True
    no_reinstallation = ("OpenCode has no command for it: with a source that names a tag, plugin remove and plugin add use the rest of the "
                         "deleted directory again and fail")

    def install(self, version: str | None) -> None:
        """An update inside the installer starts the service of the host."""
        where = ["--marketplace", self.market, "--ref", tag_of(version) if version else BRANCH] if self.market else \
            ["--ref", tag_of(version)] if version else []
        with self.service():
            self.profile.command("/bin/sh", self.installer, "--host", self.program, *where)

    def rows(self) -> list[str]:
        """The sources of the plugin in the global configuration, the only place where the host keeps them."""
        path = self.profile.home / ".config/opencode/opencode.json"
        return [source for source in read_json(path).get("plugins", ()) if SUBDIRECTORY in str(source)] if path.exists() else []

    def installed(self, version: str) -> Path:
        """The host names no directory and keeps the old ones, so this is the newest one of the version; ``connection`` checks it."""
        rows = self.rows()
        need(len(rows) == 1 and rows[0].endswith((f"#{tag_of(version)}{SUBDIRECTORY}", f"#{BRANCH}{SUBDIRECTORY}")),
             f"the host has {rows}, not {version}")
        found = [path.parent for path in self.profile.home.glob(".cache/opencode/npm/*/*/node_modules/agent-braid/package-inventory.json")
                 if read_json(path)["version"] == version]
        need(found, f"the host has no files of {version}")
        return self.checked(max(found, key=lambda path: int(path.parents[1].name)), version)

    def confirmed(self, version: str) -> Path:
        package = self.installed(version)
        self.connection(package)
        return package

    def change(self, version: str) -> Path:
        """Another tag is another source, and the host would keep both."""
        self.uninstall()
        return self.place(version)

    def restore(self, version: str) -> Path:
        """The script deletes the rest of the directory, which no command of the host does."""
        source, = self.rows()
        self.uninstall()
        for path in self.profile.home.glob(".cache/opencode/npm/*/*"):
            if not (path / "node_modules/agent-braid").exists():
                shutil.rmtree(path)
        self.host("plugin", "add", source)
        return self.installed(version)

    def uninstall(self) -> None:
        for source in self.rows():  # it takes only the exact source; another name ends with 0 and removes nothing
            self.host("plugin", "remove", source)

    def connection(self, package: Path) -> dict:
        with self.service():
            self.until(("mcp", "list"), r"\bagent-braid\s+connected\b")
            running = [command for command in processes().values() if "plugin serve" in command and str(self.profile.home) in command]
        need(len(running) == 1 and running[0].endswith(f"--plugin-root {package}"), f"the host runs the server of another package: {running}")
        return {"connected": True}

    def until(self, arguments: tuple[str, ...], expected: str) -> None:
        end = time.monotonic() + SERVICE_SECONDS
        while not re.search(expected, text := self.host(*arguments)):
            need(time.monotonic() < end, f"after {SERVICE_SECONDS} s the host says: {text.strip()[-300:]}")
            time.sleep(1)

    @contextmanager
    def service(self):
        """The commands inside start a service of the host by themselves. It gets a free port, and nothing of it is left."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        settings = self.profile.home / ".config/opencode/service.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps({"port": port}), encoding="utf-8")
        try:
            yield
        finally:
            state = self.profile.home / ".local/state/opencode/service.json"
            number = read_json(state)["pid"] if state.exists() else None
            for signal_number in (signal.SIGTERM, signal.SIGKILL):
                end = time.monotonic() + 20
                if "serve --service" in processes().get(number, ""):  # still the one that wrote the file
                    os.kill(number, signal_number)
                while "serve --service" in processes().get(number, "") and time.monotonic() < end:
                    time.sleep(0.2)


def processes() -> dict[int, str]:
    """The command line of every process."""
    done = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, timeout=60, check=True)
    return {int(number): command for number, _, command in (line.strip().partition(" ") for line in done.stdout.splitlines())}


HOSTS = {host.route: host for host in (ClaudeCode, Codex, OpenCode)}
WRITTEN_HOSTS = tuple(HOSTS)


# ----------------------------------------------------------------------------
# MCP over stdio
# ----------------------------------------------------------------------------
class Connection:
    """One client of the installed server: JSON-RPC lines, many calls in flight. The server command is the package's own."""

    def __init__(self, package: Path, env: dict[str, str], cwd: Path, log: Path) -> None:
        server = read_json(package / ".mcp.json")["mcpServers"]["agent-braid"]
        argv = [word.replace("${CLAUDE_PLUGIN_ROOT}", str(package)) for word in (server["command"], *server["args"])]
        self.log = log.open("ab")
        self.process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log)
        self.next, self.lock = 0, threading.Lock()
        self.waiting: dict[int, tuple[float, queue.Queue]] = {}
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        for line in self.process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                entry = self.waiting.pop(message.get("id"), None) if "method" not in message else None
            if entry:
                entry[1].put((time.monotonic() - entry[0], message))
        with self.lock:
            entries, self.waiting = list(self.waiting.values()), {}
        for started, answers in entries:
            answers.put((time.monotonic() - started, None))

    def send(self, method: str, params: dict | None = None, *, notify: bool = False) -> queue.Queue:
        answers: queue.Queue = queue.Queue()
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        with self.lock:
            if not notify:
                self.next += 1
                message["id"] = self.next
                self.waiting[self.next] = (time.monotonic(), answers)
            self.process.stdin.write(json.dumps(message).encode() + b"\n")
            self.process.stdin.flush()
        return answers

    @staticmethod
    def answer(answers: queue.Queue, timeout: float) -> tuple[float, dict]:
        try:
            seconds, message = answers.get(timeout=timeout)
        except queue.Empty:
            raise CheckFailed(f"a request got no answer in {timeout:.0f} s") from None
        need(message is not None, "the server ended before it answered")
        need("result" in message, f"the server answered with a protocol error: {message.get('error')}")
        return seconds, message["result"]

    def start(self) -> None:
        self.answer(self.send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                             "clientInfo": {"name": "agent-braid-qualification", "version": "1"}}), 60)
        self.send("notifications/initialized", notify=True)

    def tools(self) -> list[str]:
        return sorted(tool["name"] for tool in self.answer(self.send("tools/list"), 60)[1]["tools"])

    def ask(self, name: str, arguments: dict | None = None) -> queue.Queue:
        return self.send("tools/call", {"name": name, "arguments": arguments or {}})

    def call(self, name: str, arguments: dict | None = None, timeout: float = 120) -> dict:
        return self.answer(self.ask(name, arguments), timeout)[1]["structuredContent"]

    def close(self) -> None:
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.process.wait(30)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(10)
        self.reader.join(10)
        self.process.stdout.close()
        self.log.close()


@contextmanager
def connected(profile: Profile, package: Path, first_on_path: Path | None = None):
    env = {**profile.env, "PATH": f"{first_on_path}:{profile.env['PATH']}"} if first_on_path else profile.env
    connection = Connection(package, env, profile.home, profile.root / "server.log")
    try:
        connection.start()
        yield connection
    finally:
        connection.close()


def slow_git(work: Path, pause: float) -> Path:
    """A directory for the front of PATH with a ``git`` that waits and then is the real one."""
    folder = work / f"slow-git-{pause}"
    if not folder.exists():
        folder.mkdir()
        command = folder / "git"
        command.write_text(f'#!/bin/sh\nsleep {pause}\nexec {shlex.quote(shutil.which("git"))} "$@"\n', encoding="utf-8")
        command.chmod(0o755)
    return folder


def aim(left: str, right: str) -> dict:
    def record(name: str, resource: str, digit: str) -> dict:
        return {"aimVersion": "0.2.0-draft", "instanceId": name, "attemptId": f"{name}-1",
                "definition": {"id": "qualification-edit", "digest": "sha256:" + digit * 64},
                "inputDigest": "sha256:" + digit * 64, "dependencies": [], "readVersions": {},
                "effects": {"declared": [{"kind": "write", "resource": resource}], "inferred": [], "observed": [],
                            "coverage": {"status": "complete", "domain": "qualification fixture", "method": "fixture"}},
                "evidence": [{"property": "independence", "method": "declared", "domain": "qualification fixture",
                              "assumptions": [], "observationContract": "fixture", "executionContract": "analysis only",
                              "assuranceClass": 0}]}
    return {"analysisInputVersion": "0.1.0-alpha", "source": {"kind": "aim", "description": "qualification fixture"},
            "operations": [record("left", left, "1"), record("right", right, "2")]}


def git_request(repo: Path, *sources: str | Path) -> dict:
    """A branch name is a commit source and a path is a worktree source."""
    return {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(repo), "baseRevision": "main", "operations": [
        {"instanceId": f"op-{index}", "attemptId": f"op-{index}-1", "dependencies": [], "uncertainPaths": [],
         "source": {"kind": "worktree", "path": str(source)} if isinstance(source, Path)
         else {"kind": "commit", "revision": source}} for index, source in enumerate(sources)]}


def units(left: str, right: str) -> dict:
    return {"unitsRequestVersion": "0.1.0-alpha", "units": [
        {"id": name, "effects": [{"kind": "write", "resource": resource}]} for name, resource in (("left", left), ("right", right))]}


def work(workspace: str, kind: str, request: dict) -> dict:
    return {"workspaceId": workspace, "kind": kind, "request": request}


def class_of(value: dict) -> str:
    """The class of the only pair of an analysis that ended ok."""
    need(value["status"] == "ok", f"the call ended {value['status']}: {value['summary']}")
    report = value["result"]["report"]
    need(report["executionAuthorization"] is False, "the report gives execution authority")
    pair, = report["interactions"]
    return pair["classification"]


# ----------------------------------------------------------------------------
# The checks without a session
# ----------------------------------------------------------------------------
class Qualification:
    checks = CHECKS

    def __init__(self, args: argparse.Namespace) -> None:
        self.args, self.record = args, Record(self.checks)
        self.work: Path = args.work
        self.builds = {args.version: args.build, args.baseline_version: args.baseline}
        self.tools = self.work / "tools"
        self.source = self.work / "source"
        self.market: Market | None = None
        self.long: dict | None = None  # the request of a long call and the pause of its Git commands
        self.reserved = 0  # sessions counted in the ledger by this run
        self.stopped = ""  # why the script itself stopped before some checks
        self.record.hidden = sorted({(str(path), label) for path, label in (
            (self.work, "<work>"), (args.build, "<build>"), (args.source_archive, "<source archive>"),
            (args.second_build, "<second build>"), (args.baseline, "<baseline>"),
            (args.host_executable, "<host executable>"), (args.preflight, "<preflight>"), (args.ledger, "<ledger>"),
            (ROOT, "<checkout>"), (Path.home(), "<home>")) if path}, key=lambda item: -len(item[0]))

    @property
    def hosted(self) -> bool:
        return self.args.host != NO_HOST

    def run(self) -> dict:
        args, record = self.args, self.record
        self.tools.mkdir()
        (self.tools / "git").symlink_to(shutil.which("git"))
        if self.hosted:
            place_host(args.host_executable, self.tools, HOSTS[args.host].program)
        record.run("build-digest", lambda: check_build(args.build, args.build_sha256, args.version, args.platform,
                                                       source_archive=args.source_archive))
        record.run("build-identical", self.build_identical, after=("build-digest",))
        record.run("baseline-digest", lambda: check_build(args.baseline, args.baseline_sha256, args.baseline_version,
                                                          args.platform))
        if record.passed("build-digest"):  # another build says nothing about this one
            if self.stage(self.prepare):
                self.stage(self.first_use)
                if record.passed("baseline-digest"):
                    self.stage(self.update_and_rollback)
                    if self.hosted:
                        record.run("installer-update-branch", self.follow_branch)
        self.close_open_checks()
        self.stage(Sessions(self).run)
        self.close_open_checks()
        return record.finish()

    def stage(self, action: Callable[[], Any]) -> bool:
        """The fixtures of a group of checks. An error here stops the group, and its checks are written down as not run."""
        try:
            action()
        except Exception as exc:  # noqa: BLE001 - the record must be written in any case
            self.stopped = f"the script stopped before this check: {type(exc).__name__}: {exc}"
            print(self.record.hide(self.stopped), file=sys.stderr, flush=True)
            return False
        return True

    def build_identical(self) -> dict:
        if self.args.second_build is None:
            raise CheckNotRun("no second build was given (--second-build)")
        found = tree_digest(self.args.second_build)
        if found != self.args.build_sha256:
            first, second = inventory(self.args.build), inventory(self.args.second_build)
            names = sorted(name for name in first.keys() | second.keys() if first.get(name) != second.get(name))
            raise CheckFailed(f"the second build has the digest {found}; {len(names)} files differ: {', '.join(names[:20])}")
        return {"treeSha256": found}

    def prepare(self) -> None:
        unpack_source(self.args.source_archive, self.source)
        if self.hosted:
            home = self.work / "market-home"
            home.mkdir()
            self.market = Market(self.work / "market.git", base_environment(home, self.work, self.tools))
            if self.record.passed("baseline-digest"):
                self.market.publish(self.args.baseline, self.args.baseline_version, move_branch=True)
                self.market.publish(self.args.build, self.args.version, move_branch=False)
            else:
                self.market.publish(self.args.build, self.args.version, move_branch=True)

    def close_open_checks(self) -> None:
        """Give a reason of its own to every check that the parameters or an earlier result left out."""
        for name, (needs, _says) in CHECKS.items():
            if name in self.record.results or needs == "session" and not self.stopped:
                continue
            if self.stopped:
                reason = self.stopped
            elif not self.record.passed("build-digest"):
                reason = "prerequisite without a pass: build-digest"
            elif needs == "host" and not self.hosted:
                reason = "needs a host, and this run has none (--host none)"
            else:
                reason = "prerequisite without a pass: baseline-digest"
            self.record.put(name, NOT_RUN, reason)

    def profile(self, name: str) -> tuple[Profile, PackageOnly | NativeHost]:
        profile = Profile(self.work / name, self.tools, self.market.path if self.market else None)
        if self.hosted:
            return profile, HOSTS[self.args.host](profile, self.builds, self.source / "install.sh", self.market.path)
        (profile.root / "cache").mkdir()
        return profile, PackageOnly(profile, self.builds)

    # -- a new user --------------------------------------------------------------
    def first_use(self) -> None:
        run = self.record.run
        profile, driver = self.profile("fresh")
        place: dict[str, Any] = {}

        def install() -> dict:
            place["package"] = driver.place(self.args.version)
            return {"route": driver.route, "version": self.args.version}

        if self.hosted:
            run("installer-fresh", install)
            installed = ("installer-fresh",)
        else:
            install()
            installed = ("build-digest",)
        repo = profile.repository("app")
        trees = profile.worktrees(repo)

        def package() -> Path:
            return place["package"]

        def doctor() -> dict:
            value = profile.plugin(package(), "doctor")
            need(value["package"]["status"] == "verified" and value["runtimeIncluded"], "doctor does not verify the package")
            need(value["pluginVersion"] == self.args.version, f"doctor names version {value['pluginVersion']}")
            return value

        def unregistered() -> dict:
            value = doctor()
            need(value["verdict"] == "action-required" and [item["code"] for item in value["problems"]] == ["setup-required"],
                 f"the verdict is {value['verdict']} with {[item['code'] for item in value['problems']]}")
            need(not profile.state(), "doctor wrote data")
            return {"verdict": value["verdict"], "files": value["package"]["files"]}

        def registered() -> dict:
            value = doctor()
            need(value["verdict"] == "ok" and not value["problems"],
                 f"the verdict is {value['verdict']} with {[item['code'] for item in value['problems']]}")
            return {"verdict": value["verdict"]}

        def register() -> dict:
            where = trees[0]  # from inside a worktree, where an agent usually is
            preview = profile.plugin(package(), "register", "--dry-run", cwd=where)
            need(preview["status"] == "preview" and not profile.state(), "the dry run wrote data")
            refused = profile.plugin(package(), "register", cwd=where, answer="n\n", accept=(1,))
            need(refused["status"] == "cancelled" and not profile.state(), "the answer no wrote data")
            value = profile.plugin(package(), "register", cwd=where, answer="y\n")
            need(value["status"] == "registered" and value["sourceRoot"] == str(repo), f"the registration says {value['status']}")
            need(sorted(value["added"]) == sorted(map(str, trees)) and not value["skipped"], "the worktrees are not the ones of Git")
            row, = profile.plugin(package(), "workspaces")["workspaces"]
            need(row["runtimeEnabled"] is False and row["grantStore"] is None and value["executionAuthorization"] is False,
                 "the registration gives execution authority")
            before = profile.state()
            again = profile.plugin(package(), "register", "--yes", cwd=where)
            need(again["status"] == "already-registered" and profile.state() == before, "the second registration changed data")
            place["workspace"] = row["workspaceId"]
            return {"worktrees": len(value["added"]), "commands": 1, "questions": 1}

        run("doctor-unregistered", unregistered, after=installed)
        run("register-one-step", register, after=installed)
        ready = ("register-one-step",)
        run("doctor-registered", registered, after=ready)

        def status() -> dict:
            with connected(profile, package()) as client:
                names, value = client.tools(), client.call("plugin-status")["result"]
            need(names == TOOLS, f"the tools are {names}")
            need(value["status"] == "configured" and value["pluginVersion"] == self.args.version, f"the status is {value['status']}")
            need(value["registryHome"] == str(profile.data), "the server uses another registry")
            need([row["workspaceId"] for row in value["workspaces"]] == [place["workspace"]], "the workspace is not served")
            need(value["registryProblem"] is None and value["reconnectRequired"] is False
                 and value["executionAuthorization"] is False, "the status has a problem, a reconnection or authority")
            return {"tools": names, "status": value["status"]}

        run("plugin-status", status, after=ready)
        if self.hosted:
            run("host-connection", lambda: driver.connection(package()), after=ready)

        def classes(kind: str, requests: list[tuple[dict, str]]) -> dict:
            with connected(profile, package()) as client:
                found = [class_of(client.call("analyze-work", work(place["workspace"], kind, request))) for request, _ in requests]
            expected = [name for _, name in requests]
            need(found == expected, f"the classes are {found}, not {expected}")
            return {"classes": found}

        run("analysis-aim", lambda: classes("aim", [
            (aim("shared.txt", "shared.txt"), "conflicting"), (aim("src", "src/a.py"), "conflicting"),
            (aim("a.txt", "b.txt"), "independent-candidate")]), after=ready)
        run("analysis-git", lambda: classes("git", [
            (git_request(repo, "left", "right"), "conflicting"), (git_request(repo, "left", "apart"), "independent-candidate"),
            (git_request(repo, *trees), "conflicting")]), after=ready)

        def unit_classes() -> dict:
            found = classes("units", [(units("shared.txt", "shared.txt"), "conflicting")])
            with connected(profile, package()) as client:
                apart = client.call("analyze-work", work(place["workspace"], "units", units("a.txt", "b.txt")))
            separate = class_of(apart) if apart["status"] == "ok" else apart["status"]
            need(separate in {"refused", "unknown"}, f"separate units are answered {separate}")
            return {**found, "separateUnits": separate}

        run("analysis-units", unit_classes, after=ready)
        run("false-safe-corpus", lambda: self.corpus(profile, package()), after=installed)
        run("parallel-8", lambda: self.parallel(profile, package(), place["workspace"], repo), after=ready)
        run("long-call", lambda: self.long_call(profile, package(), place["workspace"], repo), after=ready)
        run("parallel-8-long", lambda: self.parallel_long(profile, package(), place["workspace"]), after=("long-call",))
        self.deleted_directory(profile, driver, place, repo, ready)
        run("delete-data", lambda: self.delete_data(profile, package(), repo, trees), after=ready)

    def corpus(self, profile: Profile, package: Path) -> dict:
        python = package / "runtime" / self.args.platform / "bin/python3.12"
        done = profile.command(python, "-I", "-B", self.source / "scripts/run_false_safe_corpus.py", "--installed", accept=(0, 1, 2))
        value = json.loads(done.stdout)
        need(value["analyzerSource"] == "installed", "the corpus did not run on the installed package")
        need(value["falseSafeCount"] == 0, f"{value['falseSafeCount']} false safe answers: {value['falseSafeIds']}")
        need(value["mismatchCount"] == 0 and done.returncode == 0, f"cases with another class: {value['mismatchIds']}")
        return {key: value[key] for key in ("corpusSha256", "ruleSet", "caseCount", "caseCountByRoute", "falseSafeCount",
                                            "mismatchCount")}

    def parallel(self, profile: Profile, package: Path, workspace: str, repo: Path) -> dict:
        cases = [("git", git_request(repo, "left", "right"), "conflicting"),
                 ("git", git_request(repo, "left", "apart"), "independent-candidate"),
                 ("aim", aim("shared.txt", "shared.txt"), "conflicting"), ("aim", aim("a.txt", "b.txt"), "independent-candidate")] * 2
        with connected(profile, package) as client:
            asked = [client.ask("analyze-work", work(workspace, kind, request)) for kind, request, _ in cases]
            answers = [client.answer(item, 120) for item in asked]
        found = [class_of(value["structuredContent"]) for _, value in answers]
        need(found == [expected for *_, expected in cases], f"the classes are {found}")
        return {"calls": 8, "ok": 8, "slowestSeconds": round(max(seconds for seconds, _ in answers), 1)}

    def long_call(self, profile: Profile, package: Path, workspace: str, repo: Path) -> dict:
        """An analysis whose Git commands wait before they run, with a longer pause until it takes long enough."""
        request, pause, tried = work(workspace, "git", git_request(repo, "left", "apart")), 0.3, []
        for _ in range(5):
            with connected(profile, package, slow_git(self.work, pause)) as client:
                seconds, value = client.answer(client.ask("analyze-work", request), 360)
            tried.append({"pauseSeconds": pause, "seconds": round(seconds, 1)})
            found = class_of(value["structuredContent"])
            need(found == "independent-candidate", f"the class is {found}")
            if seconds >= LONG_SECONDS:
                self.long = {"request": request, "pause": pause}
                return {"tried": tried}
            pause = round(pause * max(1.2, 1.3 * LONG_SECONDS / seconds), 2)
        raise CheckNotRun(f"no analysis took {LONG_SECONDS} s: {tried}")

    def parallel_long(self, profile: Profile, package: Path, workspace: str) -> dict:
        with connected(profile, package, slow_git(self.work, self.long["pause"])) as client:
            asked = [client.ask("analyze-work", self.long["request"]) for _ in range(8)]
            answers = [client.answer(item, 360) for item in asked]
            answers = [(seconds, value["structuredContent"]) for seconds, value in answers]
            busy = [value for _, value in answers if value["status"] != "ok"]
            codes = [(value.get("result") or {}).get("code") for value in busy]
            again = [client.call("analyze-work", self.long["request"], 360)["status"] for _ in busy]
        slowest = max(seconds for seconds, _ in answers)
        detail = {"calls": 8, "ok": 8 - len(busy), "admissionBusy": codes.count("admission-busy"),
                  "resultSeconds": sorted(round(seconds, 1) for seconds, value in answers if value["status"] == "ok"),
                  "refusalSeconds": sorted(round(seconds, 1) for seconds, value in answers if value["status"] != "ok"),
                  "sentAgainOk": again.count("ok")}
        need(set(codes) <= {"admission-busy"}, f"a call was refused for another reason: {detail}")
        need(len(busy) < 8, f"no call gave its result: {detail}")
        need(all("send" in value["summary"].lower() for value in busy), "the refusal does not say to send the call again")
        need(slowest <= CLIENT_LIMIT_SECONDS, f"an answer took more than {CLIENT_LIMIT_SECONDS} s: {detail}")
        need(set(again) <= {"ok"}, f"a call sent again has no result: {detail}")
        return detail

    def deleted_directory(self, profile: Profile, driver: PackageOnly | NativeHost, place: dict, repo: Path, ready: tuple) -> None:
        """An update can delete the directory of a running server. One connection serves the two checks."""
        run, held = self.record.run, {}
        runtime = profile.repository("runtime")

        def deleted() -> dict:
            grants = profile.root / "grants"  # empty: this script issues no grant
            grants.mkdir(mode=0o700)
            options = ("setup", "--source-root", runtime, "--enable-runtime", "--grant-store", grants)
            preview = profile.plugin(place["package"], *options)
            profile.plugin(place["package"], *options, "--apply", "--preview-digest", preview["previewDigest"])
            rows = profile.plugin(place["package"], "workspaces")["workspaces"]
            held["workspace"], = (row for row in rows if row["sourceRoot"] == str(runtime))
            client = held["client"] = Connection(place["package"], profile.env, profile.home, profile.root / "server.log")
            client.start()
            client.tools()
            shutil.rmtree(place["package"])
            found = {"plugin-status": client.call("plugin-status")}
            for kind, request in (("aim", aim("shared.txt", "shared.txt")), ("git", git_request(repo, "left", "right")),
                                  ("units", units("shared.txt", "shared.txt"))):
                found[kind] = client.call("analyze-work", work(place["workspace"], kind, request))
            bad = {name: value["summary"] for name, value in found.items() if value["status"] != "ok"}
            need(not bad, f"after the deletion: {bad}")
            return {"answered": list(found)}

        def recover() -> dict:
            client, row = held["client"], held["workspace"]
            commits = {name: profile.git(runtime, "rev-parse", name) for name in ("main", "left", "apart")}
            tree = profile.git(runtime, "merge-tree", "--write-tree", "left", "apart")
            request = {"gitRuntimeRequestVersion": "0.1.0-alpha", "repository": str(runtime), "baseRevision": commits["main"],
                       "expectedFinalTree": tree, "order": ["left", "apart"], "operations": [
                           {"instanceId": name, "attemptId": f"{name}-1", "source": {"kind": "commit", "revision": commits[name]},
                            "dependencies": [], "uncertainPaths": [], "declaredWrites": [path]}
                           for name, path in (("left", "shared.txt"), ("apart", "other.txt"))]}
            common = {"workspaceId": row["workspaceId"]}
            prepared = client.call("prepare", {**common, "request": request, "runDirectory": f"{row['resultRoot']}/run"}, 360)
            need(prepared["status"] == "ok", f"prepare ended {prepared['status']}: {prepared['summary']}")
            plan = prepared["result"]
            need(isinstance(plan, dict) and "runtimeManifest" in plan, "prepare gave no plan inline")
            status = client.call("status", {**common, "plan": plan}, 360)
            need(status["status"] == "ok", f"status ended {status['status']}: {status['summary']}")
            value = client.call("recover", {**common, "plan": plan, "grantId": "0" * 32, "action": "abort"}, 360)
            need(value["status"] == "refused", f"recover without a grant ended {value['status']}: {value['summary']}")
            return {"prepare": "ok", "status": status["result"]["status"], "recover": "refused", "limit": NO_RECOVERY}

        try:
            run("version-dir-deleted", deleted, after=ready)
            run("version-dir-deleted-recover", recover, after=("version-dir-deleted",))
        finally:
            if "client" in held:
                held["client"].close()

        def reinstall() -> dict:
            before = profile.state()
            place["package"] = driver.restore(self.args.version)
            need(profile.plugin(place["package"], "doctor")["verdict"] == "ok", "doctor does not say ok")
            return same_state(before, profile.state())

        deleted_now = "package" in place and not place["package"].exists()
        reason = getattr(driver, "no_reinstallation", "")
        if self.hosted and not reason:
            run("reinstall-after-deletion", reinstall, after=() if deleted_now else ("version-dir-deleted",))
            return
        if reason:
            self.record.put("reinstall-after-deletion", NOT_RUN, reason)
        if deleted_now:  # put back by this script, for delete-data: it says nothing about the product
            place["package"] = driver.restore(self.args.version)

    @staticmethod
    def delete_data(profile: Profile, package: Path, repo: Path, trees: list[Path]) -> dict:
        if not package.exists():
            raise CheckNotRun("the package was not put back after the deletion of its directory")
        preview = profile.plugin(package, "setup", "--telemetry", "local")
        profile.plugin(package, "setup", "--telemetry", "local", "--apply", "--preview-digest", preview["previewDigest"])
        workspace = next(row for row in profile.plugin(package, "workspaces")["workspaces"] if row["sourceRoot"] == str(repo))
        with connected(profile, package) as client:  # so that there are results and telemetry to delete
            class_of(client.call("analyze-work", work(workspace["workspaceId"], "aim", aim("a.txt", "b.txt"))))
        before = profile.state()
        shown = profile.plugin(package, "delete-data", "--dry-run")
        areas = [area["name"] for area in shown["areas"]]
        need(shown["status"] == "preview" and profile.state() == before, "the dry run changed data")
        need({"registry", "results", "telemetry"} <= set(areas), f"the list has only {areas}")
        foreign = profile.data / "foreign.txt"
        foreign.write_text("not of Agent Braid\n", encoding="utf-8")
        blocked = profile.plugin(package, "delete-data", "--yes", accept=(2,))
        foreign.unlink()
        need(blocked["status"] == "blocked" and profile.state() == before, "a foreign file did not stop the deletion")
        files = {path: file_hash(path) for root in (repo, *trees) for path in root.rglob("*") if path.is_file()}
        done = profile.plugin(package, "delete-data", "--yes")
        left = profile.state()
        need(done["status"] == "deleted" and not left, f"the deletion says {done['status']} and leaves {sorted(left)[:5]}")
        need(all(path.is_file() and file_hash(path) == digest for path, digest in files.items()), "a repository changed")
        need(profile.plugin(package, "delete-data", "--yes")["status"] == "nothing-to-delete", "a second run found data")
        return {"areas": areas, "files": sum(area["files"] for area in shown["areas"]), "left": 0}

    # -- a user of the baseline ----------------------------------------------------
    def populate(self, profile: Profile, package: Path) -> dict:
        """What a user of the baseline has: two repositories, one with worktrees, local telemetry and results."""
        first, second = profile.repository("first"), profile.repository("second")
        worktree = profile.worktrees(first)[0]
        for options in (("--source-root", first, "--worktree-root", worktree), ("--source-root", second), ("--telemetry", "local")):
            preview = profile.plugin(package, "setup", *options)
            profile.plugin(package, "setup", *options, "--apply", "--preview-digest", preview["previewDigest"])
        for _ in range(2):  # more use than after the change of version, so that counters that start again are lower
            self.use(profile, package)
        state = profile.state()
        need(any("telemetry" in name for name in state) and any("/results/" in name for name in state),
             "the baseline left no results or no telemetry, so the comparison would show little")
        return {"first": first, "second": second}

    @staticmethod
    def rows(profile: Profile, package: Path) -> list[dict]:
        return profile.plugin(package, "workspaces")["workspaces"]

    def use(self, profile: Profile, package: Path) -> int:
        """One analysis in every registered workspace over stdio."""
        rows = self.rows(profile, package)
        with connected(profile, package) as client:
            for row in rows:
                found = class_of(client.call("analyze-work", work(row["workspaceId"], "git",
                                                                  git_request(Path(row["sourceRoot"]), "left", "apart"))))
                need(found == "independent-candidate", f"the class is {found}")
        return len(rows)

    def moved(self, profile: Profile, old: Path, version: str, change: Callable[[], Path], server_starts: bool = False) -> tuple[Path, dict]:
        """Change the version and use every workspace with it. The data is compared after the change and again after the use.

        ``server_starts``: the host starts the server during the change, so the counters may already grow there, and nothing else."""
        rows = self.rows(profile, old)
        before = profile.state()  # after the last command of the old version
        package = change()
        if server_starts:
            kept_state(before, profile.state(), 0)
        else:
            same_state(before, profile.state())
        need(self.rows(profile, package) == rows, "the two versions read other workspaces from one registry")
        doctor = profile.plugin(package, "doctor")
        need(doctor["package"]["status"] == "verified" and doctor["pluginVersion"] == version, "doctor does not verify the package")
        need(doctor.get("verdict", "ok") == "ok" and doctor["status"] == "configured", "doctor finds a problem")
        used = self.use(profile, package)
        return package, {**kept_state(before, profile.state(), used), "workspacesUsed": used, "version": version,
                         "doctor": {"package": doctor["package"]["status"], "status": doctor["status"], "verdict": doctor.get("verdict")}}

    def update_and_rollback(self) -> None:
        run, args = self.record.run, self.args
        profile, driver = self.profile("update")
        held: dict[str, Any] = {}

        def move(version: str) -> dict:
            held["package"], result = self.moved(profile, held["package"], version, lambda: driver.change(version))
            return {**result, "route": driver.route}

        def update() -> dict:
            held["package"] = driver.place(args.baseline_version)
            self.populate(profile, held["package"])
            return move(args.version)

        def rollback() -> dict:
            third = profile.repository("third")  # registered by the candidate, read by the baseline
            profile.worktrees(third)
            value = profile.plugin(held["package"], "register", "--yes", cwd=third)
            need(value["status"] == "registered" and len(value["added"]) == 2, "the candidate did not register the third repository")
            self.use(profile, held["package"])
            return move(args.baseline_version)

        def on_host(version: str) -> dict:
            """What the host itself has now, read again after the use."""
            return {"version": version, "packageInventorySha256": file_hash(driver.confirmed(version) / "package-inventory.json")}

        def uninstall() -> dict:
            before = profile.state()
            driver.uninstall()
            need(not driver.rows(), "the host still lists the plugin")
            return same_state(before, profile.state())

        run("update-keeps-data", update)
        if self.hosted:
            run("installer-update-tag", lambda: on_host(args.version), after=("update-keeps-data",))
        run("rollback-keeps-data", rollback, after=("update-keeps-data",))
        if self.hosted:
            run("installer-rollback", lambda: on_host(args.baseline_version), after=("rollback-keeps-data",))
            run("uninstall-keeps-data", uninstall, after=("rollback-keeps-data",))

    def follow_branch(self) -> dict:
        profile, driver = self.profile("branch")
        driver.install(None)
        package = driver.installed(self.args.baseline_version)
        self.populate(profile, package)

        def follow() -> Path:
            self.market.follow(self.args.version)
            driver.follow()
            return driver.confirmed(self.args.version)

        return self.moved(profile, package, self.args.version, follow, driver.follow_starts_server)[1]


# ----------------------------------------------------------------------------
# The checks with a model session
# ----------------------------------------------------------------------------
def signed_in() -> bool:
    """Linux keeps the sign-in of the host in a file, which is not opened here. macOS keeps it in the Keychain, which nothing here
    asks: there the first session shows it."""
    return sys.platform == "darwin" or (measure.user_home() / ".claude/.credentials.json").is_file()


class SessionRoute(measure.HostRoute):
    """The route of the measurement with another surface: no built-in tool, and one MCP server, that of the package under test.

    The server gets the environment of the tools and never the home of the user."""

    SERVER = "agent-braid"
    PREFIX = f"mcp__{SERVER}__"
    ALLOWED = (f"{PREFIX}analyze-work", f"{PREFIX}plugin-status")
    # What the host may add by itself: a tool that it cannot remove, and those that read the resources of the one server.
    ADDED = {"EndConversation", "ListMcpResourcesTool", "ReadMcpResourceTool", "ReadMcpResourceDirTool"}

    def environment(self) -> dict[str, str]:
        return {**super().environment(), "ENABLE_TOOL_SEARCH": "false"}  # the tools are there without a search

    def session(self, package: Path, server_path: str | None) -> list[str]:
        """The command of one session. ``server_path`` replaces the PATH of the server only."""
        text = (package / ".mcp.json").read_text(encoding="utf-8").replace("${CLAUDE_PLUGIN_ROOT}", str(package))
        env = self.tool_environment()
        server = {**json.loads(text)["mcpServers"][self.SERVER], "env": {**env, "PATH": server_path or env["PATH"]}}
        return [str(self.executable), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--session-id", str(uuid.uuid4()), "--no-session-persistence", "--model", measure.REGISTERED["model"],
                "--max-turns", str(measure.REGISTERED["maxTurns"]), "--setting-sources", "project",
                "--settings", measure.SESSION_SETTINGS, "--disable-slash-commands",
                "--permission-mode", measure.REGISTERED["permissionMode"], "--tools", "", "--allowedTools", *self.ALLOWED,
                "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": {self.SERVER: server}}), "--plugin-dir", str(package)]

    def problems(self, event: dict, package: Path, version: str) -> list[str]:
        """What is wrong with the first event: the checks of the measurement, and this surface in the place of its own."""
        tools = set(event.get("tools", ()))
        found = self.check_init({**event, "tools": (), "mcp_servers": ()}, {"agent-braid": package}, version)
        servers = [(server.get("name"), server.get("status")) for server in event.get("mcp_servers", ())]
        if servers != [(self.SERVER, "connected")] or event.get("mcp_server_errors"):
            found.append("mcp-servers")
        foreign = sorted(tool for tool in tools - self.ADDED if not tool.startswith(self.PREFIX))
        if foreign or not tools.issuperset(self.ALLOWED):
            found.append(f"tools {', '.join(foreign) or 'missing'}")
        return found


class Sessions:
    """Four sessions of Claude Code in print mode, each reserved in the ledger first. Off unless asked for.

    Each one has a new copy of the package, a new repository and new data, all below ``--work``."""

    SECONDS = 900

    def __init__(self, owner: Qualification) -> None:
        self.owner, self.args, self.record = owner, owner.args, owner.record
        self.over = ""  # why no other session may start

    def switched_off(self) -> str | None:
        if not self.owner.hosted:
            return "needs a host session, and this run has no host (--host none)"
        if self.args.host != ClaudeCode.route:
            return "needs a host session, and the sessions are written for Claude Code only"
        if not self.args.run_host_sessions:
            return "needs a host session; declared and not started (--run-host-sessions was not given)"
        if not signed_in():
            return "needs a host session, and there is no person signed in to the host on this machine"
        return None

    def missing(self) -> str | None:
        if reason := self.switched_off():
            return reason
        if not self.record.passed("register-one-step") or self.owner.long is None:
            return "prerequisite without a pass: register-one-step, long-call"
        return None

    def used_up(self, ahead: int = 0) -> str | None:
        """Why the next session may not start, after ``ahead`` more; the cap itself is refused by the ledger."""
        counts = Ledger(self.args.ledger).summary()["sessions"][self.args.host]
        if counts["open"]:
            return "a session of this host is reserved and not settled; one session at a time"
        if counts["byPurpose"].get("qualification", 0) + ahead >= PLANNED_SESSIONS:
            return f"the plan has {PLANNED_SESSIONS} sessions for the qualification, and they are used"
        return None

    def run(self) -> None:
        names = [name for name, (needs, _says) in CHECKS.items() if needs == "session" and name not in self.record.results]
        if not names:
            return
        reason = self.missing()
        if reason:
            for name in names:
                self.record.put(name, NOT_RUN, reason)
            return
        try:
            self.route = SessionRoute(self.args.host_executable, measure.fresh(self.owner.work / "session"))
            self.package = self.route.work / "package"
            self.digest = measure.tree_digest(plugin_of(self.args.build))
            self.route.prepare()
            self.host = self.route.host()
            if self.host is None:
                self.over = "no installed host, or the pinned copy has another version"
        except measure.Refused as exc:
            self.over = f"the route refused: {exc}"

        def expect(calls: list[dict], count: int, classes: set[str]) -> dict:
            found = [class_of(call["value"]) for call in calls if call["name"] == "analyze-work"]
            need(len(found) == count and set(found) == classes, f"the session has the results {found}")
            return {"results": len(found), "seconds": [round(call["seconds"], 1) for call in calls]}

        def one() -> dict:
            return expect(self.session([("right", "once")]), 1, {"conflicting"})

        def eight() -> dict:
            return expect(self.session([("right", "eight times, as eight parallel tool calls in one message,")]), 8, {"conflicting"})

        def slow() -> dict:
            calls = self.session([("apart", "once")], slow=True)
            result = expect(calls, 1, {"independent-candidate"})
            if calls[-1]["seconds"] < LONG_SECONDS:
                raise CheckNotRun(f"the call took only {calls[-1]['seconds']:.1f} s in the session")
            return result

        def deleted() -> dict:
            return expect(self.session([("right", "once"), ("right", "once more")], delete=True), 2, {"conflicting"})

        for name, action in zip(names, (one, eight, slow, deleted), strict=True):
            self.record.run(name, action)

    def stop(self, reason: str) -> NoReturn:
        """This check and those after it say nothing about the product, and no other session is spent."""
        self.over = reason
        raise CheckNotRun(reason)

    def prepare(self) -> tuple[Path, str]:
        """A new copy of the package and a new registered repository; returns it with the identifier of its workspace."""
        fixture = self.route.box / "fixture"
        repo = fixture / "home/projects/app"
        self.route.check_directory(repo)
        self.route.prepare()
        shutil.rmtree(self.package, ignore_errors=True)
        shutil.copytree(plugin_of(self.args.build), self.package, symlinks=True)
        profile = Profile(fixture, self.owner.tools)
        profile.env = self.route.tool_environment()
        profile.repository("app")
        return repo, profile.plugin(self.package, "register", "--yes", cwd=repo)["workspaceId"]

    def session(self, turns: list[tuple[str, str]], slow: bool = False, delete: bool = False) -> list[dict]:
        """One session; each turn asks for the analysis of ``left`` and another branch. Returns the tool calls with their envelopes.

        ``delete`` removes the package between the turns."""
        if self.over:
            raise CheckNotRun(self.over)
        try:
            repo, workspace = self.prepare()
            env = self.route.environment()
            path = f"{slow_git(self.owner.work, self.owner.long['pause'])}:{measure.PATH}" if slow else None
            argv = self.route.session(self.package, path)
            if reason := self.used_up():
                self.stop(reason)
            identifier = Ledger(self.args.ledger).reserve(self.args.host, "qualification", "subscription", "0", env=env)
        except LedgerRefusal as exc:
            self.stop(f"the session ledger refused the session: {exc}")
        except measure.Refused as exc:
            self.stop(f"the route refused: {exc}")
        self.owner.reserved += 1
        texts = [f"Call the tool analyze-work of the server agent-braid {times} with exactly these arguments. Do not change them and "
                 f"do not call it again. Then answer with the word done.\n{json.dumps(work(workspace, 'git', git_request(repo, 'left', branch)))}"
                 for branch, times in turns]
        outcome = "interrupted"
        try:
            seen = self.converse(argv, env, repo, texts, (lambda: shutil.rmtree(self.package)) if delete else None)
            outcome = measure.outcome_of(seen)
        finally:
            Ledger(self.args.ledger).settle(identifier, None, "interrupted" if outcome == "contaminated" else outcome)
        if seen["problems"]:
            self.stop(f"the session did not have the surface that was asked for: {'; '.join(seen['problems'])}")
        if seen["service"] or outcome == "void":
            self.stop(f"the model {'stopped' if seen['assistant'] else 'never answered'}: {seen['service'] or 'no message'}")
        if not measure.holds(lambda: self.route.host() == self.host):
            self.stop("the installed or the pinned host changed during a session")
        if any(call["name"] == "analyze-work" and call.get("value", NO_ENVELOPE)["status"] == NO_ENVELOPE["status"]
               for call in seen["calls"].values()):
            self.over = "an earlier session had a call without an envelope of the server: the host may have answered in its place"
        need(outcome == "completed", f"the session ended as {outcome}")
        need(delete or measure.tree_digest(self.package) == self.digest, "the package changed during the session")
        return [call for call in seen["calls"].values() if "value" in call]

    def converse(self, argv: list[str], env: dict[str, str], cwd: Path, turns: list[str], between: Callable[[], Any] | None) -> dict:
        """Runs the host with one or more turns, as ``converse`` of the measurement does with one: it is ended at a wrong first event,
        and when this returns no process of its group is left. The keys are those that ``outcome_of`` reads, and ``service``, the
        error that the model service gave, and ``calls``."""
        seen: dict[str, Any] = {"problems": [], "assistant": 0, "expired": False, "result": None, "exit": None, "service": None, "calls": {}}
        known, answered = False, []

        def send(number: int) -> None:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, number)

        def empty() -> bool:
            until = time.monotonic() + measure.GRACE
            while time.monotonic() < until:
                try:
                    os.killpg(process.pid, 0)
                except (ProcessLookupError, PermissionError):  # macOS says the second when only ended processes are left
                    return True
                time.sleep(0.05)
            return False

        def expire() -> None:
            seen["expired"] = True
            send(signal.SIGTERM)
            if not empty():
                send(signal.SIGKILL)

        def told(number: int, _frame: Any) -> NoReturn:
            raise SystemExit(128 + number)

        with (self.route.work / "session.log").open("ab") as log:
            process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                       start_new_session=True)
            timer = threading.Timer(self.SECONDS, expire)
            before = {number: signal.signal(number, told) for number in (signal.SIGTERM, signal.SIGHUP)}
            ended = False
            try:
                timer.start()
                for index, text in enumerate(turns):
                    if index and between:
                        between()
                    with suppress(BrokenPipeError):  # the host ended; its stream says what it did
                        process.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}).encode() + b"\n")
                        process.stdin.flush()
                    for line in process.stdout:
                        try:
                            event = json.loads(line)
                        except ValueError:
                            continue
                        kind = event.get("type")
                        if not known and (kind in ("assistant", "result") or (kind, event.get("subtype")) == ("system", "init")):
                            known = True
                            seen["problems"] = self.route.problems(event, self.package, self.host["version"]) if kind == "system" \
                                else ["no-first-event"]
                        if seen["problems"]:
                            break
                        if kind == "assistant":
                            seen["service"] = event.get("error") or seen["service"]
                            seen["assistant"] += not event.get("error")
                        self.collect(event, seen["calls"])
                        if kind == "result":
                            answered.append(not event.get("is_error"))
                            break
                    if len(answered) <= index:
                        break
                seen["result"] = {"is_error": answered != [True] * len(turns)}
                ended = not seen["problems"]
            finally:
                timer.cancel()
                if not ended:
                    send(signal.SIGKILL)
                with suppress(BrokenPipeError):
                    process.stdin.close()
                try:
                    seen["exit"] = process.wait(60)
                except subprocess.TimeoutExpired:
                    send(signal.SIGKILL)
                    seen["exit"] = process.wait(60)
                if seen["expired"]:
                    timer.join()
                left = not empty()
                if left:
                    send(signal.SIGKILL)
                    left = not empty()
                process.stdout.close()
                for number, handler in before.items():
                    signal.signal(number, handler)
        if left:
            self.stop("a process of the session is still running")
        return seen

    def collect(self, event: dict, calls: dict[str, dict]) -> None:
        content = (event.get("message") or {}).get("content") if event.get("type") in {"assistant", "user"} else None
        for part in content if isinstance(content, list) else ():
            if part.get("type") == "tool_use" and part["name"].startswith(SessionRoute.PREFIX):
                calls[part["id"]] = {"name": part["name"].removeprefix(SessionRoute.PREFIX), "at": time.monotonic()}
            elif part.get("type") == "tool_result" and part.get("tool_use_id") in calls:
                call, text = calls[part["tool_use_id"]], part.get("content")
                text = "".join(item.get("text", "") for item in text) if isinstance(text, list) else str(text)
                try:
                    value = json.loads(text)
                except ValueError:
                    value = None
                if not isinstance(value, dict) or "status" not in value:  # the host cut it, or answered in its place
                    value = {**NO_ENVELOPE, "summary": text[:200]}
                call.update(value=value, seconds=time.monotonic() - call.pop("at"))


# ----------------------------------------------------------------------------
# The command line
# ----------------------------------------------------------------------------
def digest_argument(text: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", text):
        raise argparse.ArgumentTypeError("expected 64 lowercase hexadecimal digits")
    return text


def version_argument(text: str) -> str:
    if not re.fullmatch(r"\d+\.\d+\.\d+(-(alpha|beta)\.\d+)?", text):
        raise argparse.ArgumentTypeError("expected a version such as 0.1.0-alpha.10")
    return text


def run_argument(text: str) -> int:
    if not re.fullmatch(r"[1-9]\d*", text):
        raise argparse.ArgumentTypeError("expected the number of a run")
    return int(text)


def host_argument(text: str) -> str:
    found = NO_HOST if text == NO_HOST else host_registry.normalize(text)
    if found is None:
        raise argparse.ArgumentTypeError(f"expected {', '.join(WRITTEN_HOSTS)} or none")
    return found


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--version", type=version_argument, required=True, help="the version of the build")
    parser.add_argument("--platform", choices=PLATFORMS, required=True, help="the platform of this machine")
    parser.add_argument("--host", type=host_argument, required=True, help=f"{', '.join(WRITTEN_HOSTS)}, or none for the package without a host")
    parser.add_argument("--host-executable", type=Path, help="the program of the host; needed with a host, and never looked for in PATH")
    parser.add_argument("--build", type=Path, required=True, help="the output directory of build_native_plugin.py")
    parser.add_argument("--build-sha256", type=digest_argument, required=True, help="its treeSha256")
    parser.add_argument("--source-archive", type=Path, required=True, help="the archive that build_native_plugin.py wrote beside the build, in "
                        "the directory with -source after its name")
    parser.add_argument("--candidate-run", type=run_argument, help=f"the build is the artifact {CANDIDATE_ARTIFACT}-VARIANT of this run of "
                        f"{CANDIDATE_WORKFLOW}; without it the record says that the build is not the candidate")
    parser.add_argument("--second-build", type=Path, help="another build of the same source commit")
    parser.add_argument("--baseline", type=Path, required=True, help="the files of the published version to update from")
    parser.add_argument("--baseline-sha256", type=digest_argument, required=True)
    parser.add_argument("--baseline-version", type=version_argument, default="0.1.0-alpha.9")
    parser.add_argument("--work", type=Path, required=True, help="a new directory for the isolated profiles; several GB")
    parser.add_argument("--keep-work", action="store_true", help="do not delete it at the end")
    parser.add_argument("--output", type=Path, required=True, help="the JSON record, a new file outside --work")
    parser.add_argument("--run-host-sessions", action="store_true", help="also run the checks that start model sessions")
    parser.add_argument("--ledger", type=Path, help="the session ledger of the plan; needed with --run-host-sessions")
    parser.add_argument("--preflight", type=Path, help="preflight.json of spec094_measure.py, which confirmed the route of the sessions; "
                        "needed with --run-host-sessions")
    parser.add_argument("--list", action="store_true", help="print what would run and the sessions it would spend; start and write nothing")
    return parser.parse_args(argv)


def this_platform() -> str:
    system = (platform.system(), platform.machine())
    for name, known in PLATFORMS.items():
        if known == system:
            return name
    raise Refused(f"there is no package for this machine ({' '.join(system)})")


def resolve_inputs(args: argparse.Namespace, names: tuple[str, ...]) -> None:
    for name in names:
        path = getattr(args, name)
        if path is not None:
            if not path.exists():
                raise Refused(f"--{name.replace('_', '-')} does not exist")
            setattr(args, name, path.resolve())


def check_outputs(args: argparse.Namespace) -> None:
    args.work, args.output = args.work.absolute(), args.output.absolute()
    for path, label in ((args.work, "--work"), (args.output, "--output")):
        if os.path.lexists(path):
            raise Refused(f"{label} already exists")
        if not path.parent.is_dir() or path.parent.resolve() != path.parent:
            raise Refused(f"the directory of {label} must exist, and its path must have no symbolic link")
    if any((path / ".git").exists() for path in args.work.parents):
        raise Refused("--work is inside a Git repository, where Agent Braid keeps no telemetry and registers no other repository in one step")
    if args.output.is_relative_to(args.work):
        raise Refused("--output is inside --work, which is deleted at the end")
    if shutil.which("git") is None:
        raise Refused("Git was not found")


def write_record(output: Path, document: dict) -> int:
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(document, indent=2) + "\n")
    print(json.dumps({key: document[key] for key in ("status", "exitCode", "counts", "failed", "notRun")}))
    return document["exitCode"]


def validate(args: argparse.Namespace) -> None:
    """Refuse before anything is written."""
    system = (platform.system(), platform.machine())
    if PLATFORMS[args.platform] != system:
        raise Refused(f"--platform {args.platform} is not this machine ({' '.join(system)})")
    if args.version == args.baseline_version:
        raise Refused("the version and the baseline version are the same")
    resolve_inputs(args, ("build", "source_archive", "second_build", "baseline", "host_executable", "ledger", "preflight"))
    if args.second_build == args.build:
        raise Refused("--second-build is the build itself")
    if args.host == NO_HOST:
        if args.host_executable or args.run_host_sessions:
            raise Refused("--host none has no host executable and no sessions")
    elif args.host_executable is None:
        raise Refused("a host needs --host-executable")
    elif args.run_host_sessions and args.host != ClaudeCode.route:
        raise Refused("the host sessions are written for Claude Code only")
    if args.run_host_sessions:
        if args.ledger is None or args.preflight is None:
            raise Refused("--run-host-sessions needs --ledger and --preflight")
    check_outputs(args)
    if args.run_host_sessions and signed_in():
        try:
            check_route(args)
        except measure.Refused as exc:
            raise Refused(str(exc)) from exc


def check_route(args: argparse.Namespace) -> None:
    """What can be known of the sessions before anything is written or started."""
    receipt = measure.read_object(args.preflight, "preflight", route=str, protocolSha256=str)
    expected = {"ok": True, "route": measure.REGISTERED["route"], "protocolSha256": measure.registered(measure.PROTOCOL)}
    if {key: receipt.get(key) for key in expected} != expected:
        raise Refused("the route is not confirmed: --preflight is not the receipt of a good preflight with the protocol of this checkout")
    measure.check_place(args.work)
    installed = measure.HostRoute.installed()
    if not installed:
        raise Refused("there is no installed host at the places of the protocol")
    if args.host_executable in installed:
        raise Refused("--host-executable is the installed host itself, which can update itself; use a copy")


def listing(args: argparse.Namespace) -> dict:
    """What this command would run if every check passed. It reads the ledger, and it starts and writes nothing."""
    qualification = Qualification(args)
    sessions = Sessions(qualification)
    off, checks, spent = sessions.switched_off(), [], []
    for name, (needs, _says) in CHECKS.items():
        reason = None
        if needs == "host" and not qualification.hosted:
            reason = "needs a host, and this run has none (--host none)"
        elif name == "build-identical" and args.second_build is None:
            reason = "no second build was given (--second-build)"
        elif needs == "session":
            reason = off or sessions.used_up(len(spent))
            if not reason and len(spent) >= Ledger(args.ledger).summary()["sessions"][args.host]["free"]:
                reason = "the ledger has no free session of this host"
            if not reason:
                spent.append({"check": name, "host": args.host, "purpose": "qualification"})
        checks.append({"id": name, "needs": needs, "wouldRun": reason is None, "reason": reason})
    return {"sessionCount": len(spent), "sessions": spent, "checks": checks}


def environment(args: argparse.Namespace) -> dict:
    """What ran. The checks are done, so an error here is written down and stops nothing."""
    home, tools, problems = args.work / "version-home", args.work / "tools", {}
    home.mkdir()

    def version(name: str) -> str | None:
        try:
            return subprocess.run([str(tools / name), "--version"], env=base_environment(home, home, tools), capture_output=True,
                                  text=True, timeout=60, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            problems["reason"] = f"no version: {type(exc).__name__}"
            return None

    found = {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
             "python": platform.python_version(), "git": version("git"), "host": None}
    if args.host_executable:
        found["host"] = {"id": args.host, "version": version(HOSTS[args.host].program), "sha256": file_hash(args.host_executable),
                         "shield": "sandbox-exec: no Keychain, no connection to another machine" if sys.platform == "darwin" else "a new HOME only"}
    return {**found, **problems}


def build_origin(run: int | None, same_digest: bool, variant: str | None) -> dict:
    if run is None:
        return {"candidate": False, "from": "a build made here, for work in progress"}
    return {"candidate": same_digest, "from": "the artifact of a workflow run, as the caller says" if same_digest
            else "refused: build-digest did not pass", "workflow": CANDIDATE_WORKFLOW,
            "artifact": f"{CANDIDATE_ARTIFACT}-{variant}" if variant else None, "runId": run}


def qualify(args: argparse.Namespace) -> dict:
    started = datetime.now(timezone.utc)
    args.work.mkdir(mode=0o700)
    try:
        qualification = Qualification(args)
        outcome = qualification.run()
        record = qualification.record
        variant = (record.results["build-digest"].get("detail") or {}).get("variant")
        origin = build_origin(args.candidate_run, record.passed("build-digest"), variant)
        document = {
            "schema": SCHEMA, **{key: outcome[key] for key in ("status", "exitCode", "counts", "failed", "notRun")},
            "parameters": {"version": args.version, "platform": args.platform, "host": args.host,
                           "buildSha256": args.build_sha256, "variant": variant, "buildOrigin": origin,
                           "baselineVersion": args.baseline_version, "baselineSha256": args.baseline_sha256, "secondBuild": args.second_build is not None,
                           "hostSessions": args.run_host_sessions, "hostSessionsReserved": qualification.reserved,
                           "preflightSha256": file_hash(args.preflight) if args.preflight else None},
            "environment": environment(args), "startedAt": started.isoformat(timespec="seconds"),
            "finishedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checks": outcome["checks"],
            "executionAuthorization": False,
            "limits": [*([] if origin["candidate"] else ["This build is not the candidate: the record supports no claim about "
                                                         "the published bytes."]),
                       "A check that was not run is not a pass.",
                       "The marketplace was a local repository: no download from GitHub and no download time was measured.",
                       *(["OpenCode installed from the file address of that repository. Its public address is another route: the host "
                          "downloads an archive of GitHub."] if args.host == OpenCode.route else []),
                       "It is an engineering record of a script: no human observation, approval or release decision.",
                       "Eight parallel calls that all answer is claimed from parallel-8. parallel-8-long shows the documented limit "
                       "of the queue: it accepts the refusal admission-busy once for each call, and its detail has the counts.",
                       NO_RECOVERY,
                       "Without a host an update and a rollback are copies of a directory: only what the versions do with the data "
                       "is checked, not an installer.",
                       "The false-safe corpus counts its own cases only."]}
        return json.loads(qualification.record.hide(json.dumps(document)))
    finally:
        if not args.keep_work:
            shutil.rmtree(args.work, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        validate(args)
        if args.list:
            print(json.dumps(listing(args), indent=2))
            return 0
        document = qualify(args)
    except (Refused, LedgerRefusal) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    return write_record(args.output, document)


if __name__ == "__main__":
    raise SystemExit(main())
