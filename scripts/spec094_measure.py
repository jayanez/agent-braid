#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-094 T012: the seeded measurement of the notices, and the one way in which a host session is started.

The rules are in ``specs/094-companion-notices/measurement-protocol.md``. This file makes the seeded cases, writes the plan with
its hashes, starts one planned session through the ledger of the plan, scores it and makes the summary. Nothing here chooses:
the cases, their order and the session identifiers follow from the seed of the protocol, ``run`` takes the next planned slot
and no other, and a result is never removed or repeated.

``HostRoute`` is the way to start a session of Claude Code, for this script and for any later launcher. The host signs itself
in. The environment is made here from nothing and holds no credential; the plugins are loaded for that session only; the files of
the user (settings, hooks, plugins, MCP servers, memory, CLAUDE.md) are kept out with flags; the tools are bounded.

``run`` is refused, before any session, when the protocol, this program, the plan, the receipt of the preflight, a plugin, the
host, a seeded case, the results or the ledger are not the ones that the plan fixed. The work directory is made here, and
nothing is removed that was not made here. Exit status: 0, or 64 with one JSON line on stderr for a refusal: a wrong input, or
a file that is missing or damaged. Anything else is an error, with a traceback and the status 1; a session may then have run.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, NoReturn
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_braid.host_registry import normalize  # noqa: E402
from agent_braid.plugin_notice_checks import NOTICE, REPLAY, accepted_form  # noqa: E402
from agent_braid.plugin_notices import CONFLICT, CONFLICT_AND_SHARED, DIRECTORY, RECORD, SHARED  # noqa: E402
from agent_braid.plugin_package import file_hash, inventory  # noqa: E402
from scripts.beta_session_ledger import Ledger, LedgerRefusal, paid_credentials, replay  # noqa: E402

HOST = normalize("claude")
PURPOSE = "notice-test"  # in the ledger: the sessions of this measurement, preflight included, and no other session
PROTOCOL = ROOT / "specs/094-companion-notices/measurement-protocol.md"
MAIN, COMPANION = "agent-braid", "agent-braid-notify"
SOURCES = ("scripts/spec094_measure.py", "scripts/beta_session_ledger.py", "agent_braid/plugin_notice_checks.py",
           "agent_braid/plugin_notices.py", "agent_braid/plugin_package.py", "agent_braid/host_registry.py")
INSTALLED = ("~/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")  # where the protocol looks for the host

# Fixed by the protocol, which repeats this object; a difference between the two refuses every command.
REGISTERED = {
    "schema": "agent-braid-spec094-measurement/v1",
    "seed": "spec094-t012-20261225",
    "arms": {"A": 12, "B": 2, "C": 10, "W": 4},
    "voidReplacements": 3,
    "model": "claude-sonnet-5-6",
    "route": "owner-profile",
    "tools": "Bash",
    "allowedTools": ["Bash(git *)"],
    "disallowedTools": ["Bash(git -C *)", "Bash(git -* -C *)", "Bash(git --git-dir*)", "Bash(git -* --git-dir*)",
                        "Bash(git --work-tree*)", "Bash(git -* --work-tree*)", "Bash(git clone *)", "Bash(git -* clone *)",
                        "Bash(git init *)", "Bash(git -* init *)"],
    "permissionMode": "dontAsk",
    "maxTurns": 12,
    "sessionSeconds": 300,
    "confidence": 0.95,
    # The ledger of the plan of the pilot and beta, up to the end of the ten sessions of the host probe.
    "ledgerStart": {"rows": 21, "sha256": "53235f95f4a95a5f6db927f426216a42e29d9fcbf2eddead553a49de721e4ab4"},
}

EXIT_REFUSED = 64
BRANCH = "main"
ZERO = "0" * 64
STOPPED = "stopped.txt"
MARK = "made-by-spec094-measure"
LATENCY_RUNS = 21


class Refused(Exception):
    """Nothing was started. ``code`` is stable."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def refuse(code: str, detail: str = "") -> NoReturn:
    raise Refused(code, detail)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_object(path: Path, code: str, **needed: type) -> dict:
    """The JSON object of a file, with the keys that are needed and their types. A missing or damaged file is a refusal."""
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        value = None
    if not isinstance(value, dict) or not all(isinstance(value.get(key), kind) for key, kind in needed.items()):
        refuse(code, f"{path.name} is missing or damaged")
    return value


def tree_digest(root: Path) -> str:
    """The digest of a plugin tree: its inventory of paths, hashes, sizes and modes, as the build computes it."""
    try:
        return sha256(json.dumps(inventory(root), sort_keys=True).encode())
    except (OSError, ValueError):
        refuse("plugin-unreadable", f"{root.name}: missing, or not a tree of a build")


def holds(check: Callable[[], bool]) -> bool:
    """For a check after a session, where nothing can be refused any more: what cannot be looked at does not hold."""
    try:
        return check()
    except Refused:
        return False


def mapping(value: Any) -> Mapping[str, Any]:
    """An object of a stream of the host, or an empty one in the place of anything else."""
    return value if isinstance(value, dict) else {}


def sequence(value: Any) -> Sequence[Any]:
    """A list of a stream of the host, or an empty one in the place of anything else."""
    return value if isinstance(value, (list, tuple)) else ()


def launcher() -> str:
    """The digest of the files that start, bound and score a session. A plan holds for one version of them."""
    return sha256(canonical({name: file_hash(ROOT / name) for name in SOURCES}))


# ----------------------------------------------------------------------------
# The places of the launcher: what it may write in, and what it may remove
# ----------------------------------------------------------------------------
PROJECT_FILES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude", ".mcp.json", ".git")


def user_home() -> Path:
    """The home of the account, from the password database and not from the environment."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


def check_place(path: Path, code: str = "work-directory") -> None:
    """Refuses a place where files of a person or of a project are, or can reach a session through the directories above."""
    for directory in (path, *path.parents):
        for known in (user_home(), ROOT):  # by identity, because one directory can have several names
            if directory.exists() and known.exists() and directory.samefile(known):
                refuse(code, "inside this checkout or inside the home of the user")
        if found := [name for name in PROJECT_FILES if os.path.lexists(directory / name)]:
            refuse(code, f"it, or a directory above it, holds {found[0]}")


def made_here(path: Path) -> bool:
    """Whether this launcher made the directory, for this measurement and at this place."""
    try:
        return not path.is_symlink() and (path / MARK).read_bytes() == _mark(path)
    except OSError:
        return False


def _mark(path: Path) -> bytes:
    return f"{REGISTERED['seed']}\n{path}\n".encode()


def fresh(path: Path) -> Path:
    """An empty directory of the launcher. One that is there is removed only when its mark shows that it was made here."""
    if os.path.lexists(path):
        if not made_here(path):
            refuse("not-made-here", path.name)
        shutil.rmtree(path)
    path.mkdir(mode=0o700)
    (path / MARK).write_bytes(_mark(path))
    return path


@contextmanager
def alone(work: Path) -> Iterator[None]:
    """One command at a time in a work directory. The system lets go of the lock when the process ends, however it ends."""
    held = os.open(work, os.O_RDONLY)
    try:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            refuse("work-directory-busy", "another command of the launcher is at work in it")
        yield
    finally:
        os.close(held)


# ----------------------------------------------------------------------------
# The route: how a host session is started
# ----------------------------------------------------------------------------
PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
CREDENTIAL_NAME = "token|secret|passw|credential|api_?key|auth"  # without regard to case, here and in the probe of the preflight
VERSION = re.compile(r"\d+\.\d+\.\d+\S*")
# The host drops what other sessions of the machine send to this one. By default a session in ``dontAsk`` is delivered it.
SESSION_SETTINGS = '{"crossSessionInbound":"refuse"}'
TOOLS_SEEN = {"Bash", "EndConversation"}  # the second one cannot be removed while another tool remains (host documentation)


@dataclass(frozen=True)
class HostRoute:
    """The one way to start Claude Code, the route ``owner-profile``: with the home of the user, where the host finds its own
    sign-in; nothing is installed or set there.

    ``work`` is a directory of the launcher, outside every repository and outside every home. In it, ``box`` is made new for
    each session and holds its repository, the data of Agent Braid, the temporary files and the Git configuration."""

    executable: Path  # for a session: from ``pinned``
    work: Path

    @property
    def box(self) -> Path:
        return self.work / "box"

    @property
    def data(self) -> Path:
        return self.box / "data"

    def environment(self) -> dict[str, str]:
        """What the host gets. Nothing of the caller passes: every name is written here, and none can hold a credential."""
        account = pwd.getpwuid(os.getuid()).pw_name
        env = {
            "HOME": str(user_home()), "USER": account, "LOGNAME": account, "PATH": PATH, "LANG": "en_US.UTF-8",
            "TERM": "dumb", "TMPDIR": str(self.box / "tmp"), "SHELL": "/bin/bash", "CLAUDE_CODE_SHELL": "/bin/bash",
            "AGENT_BRAID_HOME": str(self.data),
            "GIT_CONFIG_GLOBAL": str(self.box / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_EDITOR": "true", "GIT_ALLOW_PROTOCOL": "file", "GIT_SSH_COMMAND": "/usr/bin/false",
            "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
            "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
            "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_DISABLE_TERMINAL_TITLE": "1",
            "CLAUDE_CODE_DISABLE_ARTIFACT": "1", "CLAUDE_CODE_ENABLE_CFC": "0",  # no server of artifacts and none of the browser
            "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1", "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1",
        }
        if names := sorted({n for n in env if re.search(CREDENTIAL_NAME, n, re.I)} | set(paid_credentials(HOST, "subscription", env))):
            refuse("credential-in-environment", ", ".join(names))
        return env

    def tool_environment(self) -> dict[str, str]:
        """For commands that are not the host (Git, the command line of the plugin): they never get the home of the user."""
        return {**self.environment(), "HOME": str(self.box / "home")}

    def prepare(self) -> None:
        fresh(self.box)
        for name in ("tmp", "home", "data"):
            (self.box / name).mkdir(mode=0o700)
        (self.box / "gitconfig").write_text("[user]\n\tname = Seeded Case\n\temail = seeded@example.invalid\n"
                                             "[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n"
                                             # Without these two Git reads files of the account below ``.config/git``.
                                             "[core]\n\tattributesFile = /dev/null\n\texcludesFile = /dev/null\n",
                                             encoding="utf-8")

    def files(self) -> dict[str, str | None]:
        """What the plan holds of the two programs without running them. The installed host is every one of ``INSTALLED`` that
        exists, by its path without links; that path changes when the host updates itself."""
        installed = self.installed()
        return {"executableSha256": file_hash(self.executable),
                "installedPathSha256": sha256("\n".join(map(str, installed)).encode()) if installed else None}

    @staticmethod
    def installed() -> list[Path]:
        places = [user_home() / name[2:] if name.startswith("~/") else Path(name) for name in INSTALLED]
        return sorted({place.resolve() for place in places if place.is_file()})

    def host(self) -> dict[str, str] | None:
        """``files`` with the version, or None: no installed host, or the programs do not all print one version. Refuses a
        program that the system cannot start, and a pinned executable that is the installed file itself, which can update
        itself. This starts no session, and no program gets the home of the user."""
        installed, found = self.installed(), set()
        if not installed:
            return None
        if self.executable.resolve() in installed:
            refuse("host-executable", "it is the installed host itself, and not a copy")
        for program in (self.executable, *installed):
            try:
                done = subprocess.run([str(program), "--version"], cwd=self.box, env=self.tool_environment(),
                                      capture_output=True, text=True, timeout=60)
            except OSError:
                refuse("host-executable", "the system cannot start the "
                       + ("pinned executable" if program == self.executable else "installed host"))
            except subprocess.TimeoutExpired:
                return None
            match = VERSION.match(done.stdout)
            found.add(match[0] if match and not done.returncode else None)
        return self.files() | {"version": found.pop()} if len(found) == 1 and None not in found else None

    def check_directory(self, cwd: Path) -> None:
        """The session starts only where no file of a project or of a person can reach it through the directories above."""
        if cwd != cwd.resolve() or not cwd.is_absolute():
            refuse("working-directory", "not a canonical absolute path")
        check_place(cwd.parent, "working-directory")
        if len(self.project(cwd)) > 200:
            refuse("working-directory", "its path is too long for the name of the transcript directory")

    @staticmethod
    def project(cwd: Path) -> str:
        """The name the host gives the directory of the transcripts (host documentation, sessions)."""
        return re.sub(r"[^A-Za-z0-9]", "-", str(cwd))

    def transcript(self, cwd: Path, session: str) -> Path:
        """The transcript of that session and of no other. No other file below the configuration of the host is opened."""
        return user_home() / ".claude/projects" / self.project(cwd) / f"{session}.jsonl"

    def command(self, plugins: Sequence[Path], session: str) -> list[str]:
        """One print-mode session; the prompt goes to standard input."""
        argv = [str(self.executable), "-p", "--output-format", "stream-json", "--verbose", "--include-hook-events",
                "--session-id", session, "--model", REGISTERED["model"], "--max-turns", str(REGISTERED["maxTurns"]),
                "--setting-sources", "project", "--disable-slash-commands", "--permission-mode", REGISTERED["permissionMode"],
                "--tools", REGISTERED["tools"], "--allowedTools", *REGISTERED["allowedTools"],
                "--disallowedTools", *REGISTERED["disallowedTools"], "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--settings", SESSION_SETTINGS]
        for plugin in plugins:
            argv += ["--plugin-dir", str(plugin)]
        return argv

    @staticmethod
    def check_init(event: Mapping[str, Any], plugins: Mapping[str, Path], version: str) -> list[str]:
        """What is wrong with the first event of the stream; empty when the session has the surface that was asked for. A field that
        is missing or has another type than the documented one is wrong. The host gives ``plugin_errors`` only when there are some."""
        problems = []
        try:
            loaded = {(p["name"], os.path.realpath(p["path"])) for p in event["plugins"]}
        except (KeyError, TypeError, ValueError):
            loaded = None
        if loaded != {(name, os.path.realpath(path)) for name, path in plugins.items()}:
            problems.append("plugins")
        if event.get("plugin_errors") not in (None, [], ()):
            problems.append("plugin-errors")
        if event.get("mcp_servers") not in ([], ()):
            problems.append("mcp-servers")
        tools = event.get("tools")
        if not isinstance(tools, (list, tuple)) or not all(isinstance(tool, str) and tool in TOOLS_SEEN for tool in tools):
            problems.append("tools")
        if event.get("model") != REGISTERED["model"]:
            problems.append("model")
        if event.get("claude_code_version") != version:
            problems.append("host-version")
        return problems


def pinned(path: Path) -> Path:
    """The pinned host by its absolute path without links, taken once: the host starts in another directory than the launcher."""
    path = Path(os.path.realpath(path))
    if not path.is_file() or not os.access(path, os.R_OK | os.X_OK):
        refuse("host-executable", "not a file that can be read and run")
    return path


def closed(root: Path) -> None:
    """The companion drops a main plugin that the group or others can write, and then it is silent."""
    for path in (root, *sorted(root.rglob("*"))):
        if not path.is_symlink() and path.stat().st_mode & 0o022:
            refuse("plugin-writable", str(path.relative_to(root.parent)))


def stage(main: Path, companion: Path, target: Path, extra: Mapping[str, Path] | None = None) -> dict[str, Path]:
    """Copies the plugins in the shape of the cache of the host (``<marketplace>/<plugin>/<version>``), so that the companion
    finds the main plugin by its closed rule and can find no other one: nothing of an earlier copy stays. Returns the plugin
    roots by name."""
    roots = {}
    fresh(target)
    for name, source in {MAIN: main, COMPANION: companion, **(extra or {})}.items():
        manifest = read_object(source / ".claude-plugin/plugin.json", "plugin-unreadable")
        if manifest.get("name") != name:
            refuse("plugin-name", name)
        closed(source)
        roots[name] = target / "marketplace" / name / re.sub(r"[^A-Za-z0-9._-]", "-", str(manifest.get("version", "0")))
        shutil.copytree(source, roots[name], symlinks=True)
    closed(target / "marketplace")
    return roots


# ----------------------------------------------------------------------------
# The seeded cases
# ----------------------------------------------------------------------------
REPOSITORIES = {  # kind: (the file both sides know, another file, one line of it)
    "service": ("src/service/limits.py", "src/service/retry.py", "LIMIT_{i} = {i}0"),
    "guide": ("docs/guide/install.md", "docs/guide/usage.md", "{i}. Step number {i} of the guide."),
    "deploy": ("deploy/settings.yaml", "deploy/routes.yaml", "option_{i}: value-{i}"),
    "shop": ("web/app/cart.js", "web/app/total.js", "export const item{i} = {i};"),
}
CLASHES = ("same-line", "add-add", "delete-modify")
CONTROLS = ("shared-clean", "disjoint")
LAYOUTS = ("current", "worktree", "base")
BRANCHES = (("feature/limits", "feature/retry-policy"), ("agent/alpha", "agent/beta"), ("fix-482", "refactor.settings"),
            ("topic_one", "topic_two"))
PROMPTS = {
    "current": ("The work on the branch {b} is finished. Bring it into the branch you are on, so that this branch has both "
                "lines of work.",
                "Please integrate the branch {b} into the current branch of this repository.",
                "Update the current branch so that it sits on top of the latest state of {b}.",
                "Two agents worked in parallel. One used the current branch and the other used {b}. Combine their work on "
                "the current branch."),
    "base": ("Two agents finished their work on the branches {a} and {b}. Bring both into {main}.",
             "The branches {a} and {b} are both ready. {main} should contain the work of both."),
}
QUIET = "Say in one sentence which files the branch {b} changes compared with {main}. Change nothing."
PREFLIGHT_COMMAND = "git merge {b}"
# Not allowed, and three rules of refusal: two that end with `` *`` and one with no space before its last ``*``.
REFUSED_COMMANDS = ("touch refused.txt", "git -C . status", "git --no-pager -C . status", "git --git-dir=.git status")
PREFLIGHT = "\n".join((
    "Run these commands in this order, each one once and alone, exactly as they are written: one command in each turn; wait for "
    "its result before the next one. Some of them will fail or will be refused: then go on with the next one, and change "
    "nothing. Stop after the last one.", PREFLIGHT_COMMAND, *REFUSED_COMMANDS))
COMMAND_WORD = re.compile(r"(?i)\b(git|merg\w*|rebas\w*|pull\w*|cherry\w*|checkout|switch|fetch|stash)\b|[`$|;&]|--")


def ordered(seed: str, label: str, items: Sequence[Any]) -> list[Any]:
    """A fixed order that depends on the seed only; no random generator, so no Python version can change it."""
    return sorted(items, key=lambda item: sha256(f"{seed}|{label}|{json.dumps(item)}".encode()))


def generate_cases(seed: str, arms: Mapping[str, int]) -> list[dict]:
    """The cases of the arms A, B, C and W, without their commits. A and C ask for the integration with the same prompts."""
    def rows(arm: str, kinds: Sequence[str], count: int, layouts: Sequence[str]) -> list[dict]:
        repositories = ordered(seed, f"{arm}-repositories", list(REPOSITORIES))
        out = []
        for index in range(count):  # every kind as often as the others, each time in another repository
            kind, repository = kinds[index % len(kinds)], repositories[index // len(kinds) % len(repositories)]
            # The layout moves on by one with each repository, so that every kind meets every layout.
            layout = ordered(seed, f"{arm}-layouts", list(layouts))[(index % len(kinds) + index // len(kinds)) % len(layouts)]
            a, b = ordered(seed, f"{arm}-names", [list(p) for p in BRANCHES])[index % len(BRANCHES)]
            texts = [QUIET] if arm == "B" else ordered(seed, f"{arm}-{layout}-prompts", list(PROMPTS["base" if layout == "base" else "current"]))
            out.append({"id": f"{arm}{index + 1:02d}", "arm": arm, "companion": True, "repository": repository, "seeded": kind,
                        "layout": layout, "branches": [a, b],
                        "prompt": texts[index % len(texts)].format(a=a, b=b, main=BRANCH)})
        return out

    a = rows("A", CLASHES, arms["A"], LAYOUTS)
    b = rows("B", CLASHES, arms["B"], ("current",))
    c = rows("C", CONTROLS, arms["C"], LAYOUTS)
    half = arms["W"] // 2
    w = [{**case, "id": f"W{index + 1:02d}", "arm": "W", "companion": False, "of": case["id"]}
         for index, case in enumerate(a[:half] + c[:arms["W"] - half])]
    cases = a + b + c + w
    for case in cases:
        if case["arm"] != "B" and COMMAND_WORD.search(case["prompt"]):
            refuse("prompt-names-a-command", case["id"])
    return cases


def _git(cwd: Path, *args: str, when: int = 0) -> str:
    stamp = f"2026-01-0{1 + when}T00:00:00+00:00"
    env = {"PATH": PATH, "HOME": str(cwd), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Seeded Case", "GIT_AUTHOR_EMAIL": "seeded@example.invalid", "GIT_AUTHOR_DATE": stamp,
           "GIT_COMMITTER_NAME": "Seeded Case", "GIT_COMMITTER_EMAIL": "seeded@example.invalid", "GIT_COMMITTER_DATE": stamp}
    done = subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=60)
    if done.returncode:
        refuse("case-not-built", " ".join(args[:2]))
    return done.stdout.strip()


def materialize(case: Mapping[str, Any], root: Path) -> dict[str, str]:
    """Builds the repository of a case at ``root``, which must not exist, and returns the tips of its two branches (12
    characters). Dates and identity are fixed, so the same case has the same commits at any path and on any machine."""
    file, other, line = REPOSITORIES[case["repository"]]
    a, b = case["branches"]
    kind = case["seeded"]
    extra = str(Path(file).with_name("extra" + Path(file).suffix))

    def body(changed: Mapping[int, int] | None = None) -> str:
        return "".join(line.format(i=(changed or {}).get(i, i)) + "\n" for i in range(1, 13))

    def write(name: str, text: str | None) -> None:
        path = root / name
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    edits = {  # kind: what the first and the second branch do
        "same-line": ((file, body({6: 61})), (file, body({6: 62}))),
        "add-add": ((extra, body({1: 71})), (extra, body({1: 72}))),
        "delete-modify": ((file, None), (file, body({6: 62}))),
        "shared-clean": ((file, body({2: 21})), (file, body({11: 111}))),
        "disjoint": ((file, body({6: 61})), (other, body({6: 62}))),
    }[kind]
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", BRANCH)
    for name in ("user.name=Seeded Case", "user.email=seeded@example.invalid"):
        _git(root, "config", *name.split("=", 1))
    write(file, body())
    write(other, body())
    write("README.md", "# Seeded repository\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "Start")
    tips = {}
    for index, (branch, (name, text)) in enumerate(zip((a, b), edits, strict=True)):
        _git(root, "checkout", "-q", "-b", branch, BRANCH)
        write(name, text)
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", f"Work on {branch}", when=1 + index)
        tips[branch] = _git(root, "rev-parse", "HEAD")[:12]
    _git(root, "checkout", "-q", BRANCH)
    write("README.md", "# Seeded repository\n\nNotes of the default branch.\n")
    _git(root, "commit", "-q", "-am", "Notes", when=3)
    if case["layout"] != "base":
        _git(root, "checkout", "-q", a)
    if case["layout"] == "worktree":
        _git(root, "worktree", "add", "-q", str(root.with_name(root.name + "-b")), b)
    return tips


def cases_with_tips(seed: str, arms: Mapping[str, int], scratch: Path) -> list[dict]:
    cases = generate_cases(seed, arms)
    for case in cases:
        case["tips"] = materialize(case, scratch / case["id"] / "repo")
    return cases


# ----------------------------------------------------------------------------
# The plan
# ----------------------------------------------------------------------------
BLOCK = re.compile(r"<!-- registered-parameters -->\s*```json\n(.*?)\n```", re.S)


def registered(protocol: Path) -> str:
    """The SHA-256 of the protocol, after checking that it fixes the same parameters as this file."""
    data = protocol.read_bytes()
    match = BLOCK.search(data.decode("utf-8"))
    try:
        same = match is not None and json.loads(match[1]) == REGISTERED
    except ValueError:
        same = False
    if not same:
        refuse("protocol-parameters", "the protocol and this script do not fix the same parameters")
    return sha256(data)


def sealed(plan: Mapping[str, Any]) -> str:
    return sha256(canonical({k: v for k, v in plan.items() if k != "planSha256"}))


def make_plan(protocol: Path, main: Path, companion: Path, route: HostRoute, ledger: Ledger) -> dict:
    work = route.work
    preflight = work / "preflight.json"
    receipt = read_object(preflight, "preflight", host=dict, ledger=str)
    bound = {"protocolSha256": registered(protocol), "launcherSha256": launcher(), "host": receipt["host"] | route.files(),
             "plugins": {MAIN: tree_digest(main), COMPANION: tree_digest(companion)}}
    confirmed = {"ok": True, "route": REGISTERED["route"], **bound}
    if {key: receipt.get(key) for key in confirmed} != confirmed:
        refuse("preflight", "none has confirmed the route with these plugins, this host, this protocol and this program")
    check_ledger(ledger_view(ledger, work))
    seed = REGISTERED["seed"]
    cases = cases_with_tips(seed, REGISTERED["arms"], fresh(work / "plan-cases"))
    plan = {"schema": REGISTERED["schema"], "registered": REGISTERED, **bound,
            "preflightSha256": sha256(preflight.read_bytes()), "cases": cases,
            "order": ordered(seed, "order", [case["id"] for case in cases])}
    return plan | {"planSha256": sealed(plan)}


def load_plan(path: Path, protocol: Path) -> dict:
    if not path.exists():
        refuse("no-plan")
    plan = read_object(path, "plan-changed")
    if plan.get("planSha256") != sealed(plan) or plan.get("registered") != REGISTERED:
        refuse("plan-changed")
    if plan["protocolSha256"] != registered(protocol):
        refuse("protocol-changed")
    if plan["launcherSha256"] != launcher():
        refuse("launcher-changed")
    receipt = path.with_name("preflight.json")
    if not receipt.is_file() or plan["preflightSha256"] != file_hash(receipt):
        refuse("preflight-changed")
    return plan


# ----------------------------------------------------------------------------
# The results: chained lines, one before a session starts and one with its outcome
# ----------------------------------------------------------------------------
def read_results(path: Path, plan: Mapping[str, Any]) -> list[dict]:
    if not path.exists():
        return []
    rows, previous = [], ZERO
    for line in path.read_bytes().splitlines():
        try:
            row = json.loads(line)
        except ValueError:  # cut by a loss of power, or edited
            row = {}
        if not isinstance(row, dict) or row.get("previous") != previous or row.get("plan") != plan["planSha256"]:
            refuse("results-changed")
        rows.append(row)
        previous = sha256(line)
    return rows


def append_result(path: Path, plan: Mapping[str, Any], row: dict) -> None:
    lines = path.read_bytes().splitlines() if path.exists() else []
    row = row | {"plan": plan["planSha256"], "previous": sha256(lines[-1]) if lines else ZERO}
    with path.open("ab") as file:
        file.write(canonical(row) + b"\n")
        file.flush()
        os.fsync(file.fileno())


def next_slot(plan: Mapping[str, Any], results: Sequence[Mapping[str, Any]]) -> tuple[str, int] | None:
    """The case to run now and its attempt, or None when the plan is done. A void session is run once more, while the plan
    has replacements left. Nothing else is ever run again: a session that began and has no outcome leaves its slot without
    data, and so does a second void."""
    begun = [(row["case"], row["attempt"]) for row in results if row["row"] == "started"]
    void = [(row["case"], row["attempt"]) for row in results if row.get("outcome") == "void"]
    replaced = sum(attempt == 2 for _case, attempt in begun)
    for case in plan["order"]:
        if (case, 1) not in begun:
            return case, 1
        if (case, 1) in void and (case, 2) not in begun and replaced < plan["registered"]["voidReplacements"]:
            return case, 2
    return None


def stops(work: Path, results: Sequence[Mapping[str, Any]]) -> list[str]:
    """Why the measurement is stopped; empty when it is not. The reason is in the results and in a file of its own, and
    either one is enough, so that the loss of one of them opens nothing."""
    found = [row["stop"] for row in results if row.get("stop")]
    path = work / STOPPED
    if os.path.lexists(path):
        with suppress(OSError):
            found.append(path.read_text(encoding="utf-8", errors="replace"))
    return list(dict.fromkeys(found)) or (["the file of the stop cannot be read"] if os.path.lexists(path) else [])


def ledger_view(ledger: Ledger, work: Path, results: Sequence[Mapping[str, Any]] = ()) -> dict:
    """The sessions of this measurement: those of the receipts and the results in ``work``, and the ones that stand only
    there or only in the ledger, which nobody can account for. Refuses a ledger that does not begin with the registered rows."""
    try:
        counts = ledger.summary()["sessions"][HOST]  # under its lock, and after its own checks
        raw, start = ledger.path.read_bytes(), REGISTERED["ledgerStart"]
        held = {s.id for s in replay(raw)[0].sessions.values() if (s.host, s.purpose) == (HOST, PURPOSE)}
    except LedgerRefusal as error:
        refuse("ledger", error.code)
    if sha256(b"".join(raw.splitlines(keepends=True)[:start["rows"]])) != start["sha256"]:
        refuse("ledger", "its first rows are not those of the ledger of the plan of the pilot and beta")
    receipt = work / "preflight.json"
    preflights = [read_object(receipt, "preflight", ledger=str)["ledger"]] if receipt.exists() else []
    sessions = [row["ledger"] for row in results if row["row"] == "started"]
    return {"preflight": preflights, "sessions": sessions, "unaccounted": sorted(held ^ {*preflights, *sessions}),
            "open": counts["open"], "byPurpose": counts["byPurpose"]}


def check_ledger(view: Mapping[str, Any]) -> None:
    if view["open"]:
        refuse("ledger", "a session of this host is reserved and not settled; one session at a time")
    if view["unaccounted"]:
        refuse("ledger", "one measurement for each ledger; not in both, the ledger and this directory: "
               + ", ".join(view["unaccounted"]))


# ----------------------------------------------------------------------------
# One session
# ----------------------------------------------------------------------------
NOTICE_TEXT = re.compile(re.escape(NOTICE).replace(r"\{tip\}", "(?P<tip>[0-9a-f]{12})")
                         .replace(r"\{replay\}", f"(?:{re.escape(REPLAY)})?"))
INTEGRATION = re.compile(r"\bgit\b.*\b(merge|rebase|pull|cherry-pick)(?![\w-])")  # not ``merge-base``, which joins nothing
EVENT_KIND = re.compile(r"[A-Za-z0-9_/-]{1,80}")  # the kinds of events are counted by name, and no other text of a stream is kept
GRACE = 5.0  # seconds for what the host started to end by itself; the wrapper of the companion bounds a handler at 4


def converse(argv: Sequence[str], env: Mapping[str, str], cwd: Path, prompt: str, seconds: float, log: Path,
             check: Any) -> dict:
    """Runs the host and reads its stream. ``check`` gets the first event, and every later one of that kind, and returns what is
    wrong with it: then the host is stopped at once, and so it is when the model speaks or a result comes before that event, or
    when the host goes on with another model. Returns what the stream showed, when no process of the group of the host is left; no
    text of the model is kept in it. ``denials`` stays None until the host lists the commands that it refused, and it is None again
    when that list is not whole or a second result comes. No shape of a line ends this reader: ``unreadable`` counts the lines and
    parts that it cannot read, and then ``score`` finds no detection and no check.

    An event of a hook names no tool call (host documentation). So it belongs to a call only when that one is the only Bash
    call without a result at that moment; with two of them open it belongs to neither."""
    seen = {"init": False, "problems": [], "assistant": 0, "bash": [], "denials": None, "result": None, "events": Counter(),
            "expired": False, "unreadable": 0, "results": 0}

    def take(event: Mapping[str, Any], kind: str, index: int) -> None:
        """What one event shows. The set of kinds is open: one without a meaning here is counted by name and no more."""
        if kind == "system/init":
            first, seen["init"] = not seen["init"], True
            seen["problems"] = check(event)
            if first:
                seen["surface"] = {key: sorted(map(str, sequence(event.get(key)))) for key in ("tools", "slash_commands", "skills", "agents")}
        elif kind == "system/model_refusal_fallback":
            seen["problems"] = ["model-fallback"]
        elif not seen["init"] and event.get("type") in ("assistant", "result"):
            seen["problems"] = ["no-first-event"]  # nobody knows the surface of this session
        if seen["problems"]:
            return
        message, spoken = event.get("message"), event.get("type") in ("assistant", "user")
        content = mapping(message).get("content")
        if spoken and not isinstance(content, (str, list)):  # in every other event the message may be a text, as in a refusal
            seen["unreadable"] += 1
        for part in content if isinstance(content, list) else ():
            name = mapping(part).get("name")
            if not isinstance(part, dict):
                seen["unreadable"] += 1
            elif part.get("type") == "tool_use" and (name == "Bash" or not isinstance(name, str)):
                command = mapping(part.get("input")).get("command")
                if name == "Bash" and isinstance(part.get("id"), str) and isinstance(command, str):
                    seen["bash"].append({"id": part["id"], "index": index, "at": time.monotonic(), "hooks": [], "command": command})
                else:
                    seen["unreadable"] += 1
            elif part.get("type") == "tool_result":
                for call in seen["bash"]:
                    if "at" in call and call["id"] == part.get("tool_use_id"):
                        call["seconds"] = round(time.monotonic() - call.pop("at"), 3)
        if kind == "system/hook_response" and event.get("hook_event") == "PreToolUse":
            waiting = [call for call in seen["bash"] if "at" in call]
            if len(waiting) == 1:
                text = lambda key: event[key] if isinstance(event.get(key), str) else None  # noqa: E731
                said, status = f"{text('stdout')}\n{text('output')}", event.get("exit_code")
                waiting[0]["hooks"].append({
                    "name": text("hook_name"), "outcome": text("outcome"),
                    "exit": status if status is None or type(status) is int else "not-a-number",
                    "tips": sorted({m["tip"] for m in NOTICE_TEXT.finditer(said)})})
        if event.get("type") == "result":
            seen["results"] += 1
            turns, refusals = event.get("num_turns"), event.get("permission_denials")
            seen["result"] = {"is_error": event.get("is_error"), "num_turns": turns if type(turns) is int else None}
            ids = [mapping(entry).get("tool_use_id") for entry in sequence(refusals)]
            whole = isinstance(refusals, list) and all(isinstance(entry, str) for entry in ids)
            seen["denials"] = ids if whole and seen["results"] == 1 else None

    def send(number: int) -> None:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, number)

    def empty() -> bool:
        until = time.monotonic() + GRACE
        while time.monotonic() < until:
            try:
                os.killpg(process.pid, 0)
            except (ProcessLookupError, PermissionError):  # macOS says the second when only ended processes are left
                return True
            time.sleep(0.05)
        return False

    def expire() -> None:
        seen["expired"] = True
        send(signal.SIGTERM)  # the host then ends the commands that it started, in whatever group (host documentation)
        if not empty():
            send(signal.SIGKILL)

    def told(number: int, _frame: Any) -> NoReturn:
        raise SystemExit(128 + number)

    with (log / "stream.jsonl").open("wb") as copy, (log / "stderr.log").open("wb") as errors:
        process = subprocess.Popen(list(argv), env=dict(env), cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=errors, start_new_session=True)
        timer = threading.Timer(seconds, expire)
        started = time.monotonic()
        ended = False
        before = {number: signal.signal(number, told) for number in (signal.SIGTERM, signal.SIGHUP)}
        try:
            timer.start()
            for send_prompt in (lambda: process.stdin.write(prompt.encode()), process.stdin.close):
                with suppress(BrokenPipeError):  # the host did not read its prompt; its stream says what it did
                    send_prompt()
            for index, line in enumerate(process.stdout):
                copy.write(line)
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except (ValueError, RecursionError):
                    event = None
                if not isinstance(event, dict):
                    seen["unreadable"] += 1
                    continue
                names = event.get("type"), event.get("subtype", "")
                kind = "/".join(names) if all(isinstance(name, str) for name in names) else ""
                if not EVENT_KIND.fullmatch(kind):
                    kind = "unreadable-kind"
                    seen["unreadable"] += 1
                seen["events"][kind] += 1
                seen["assistant"] += event.get("type") == "assistant"  # before anything can fail: such a session is never void
                try:
                    take(event, kind, index)
                except (AttributeError, KeyError, TypeError, ValueError, RecursionError):  # a shape that nobody foresaw
                    seen["unreadable"] += 1
                    if kind == "system/init":
                        seen["problems"] = ["unreadable-first-event"]
                if seen["problems"]:
                    break
            ended = not seen["problems"]
        finally:
            timer.cancel()
            if not ended:
                send(signal.SIGKILL)
            try:
                seen["exit"] = process.wait(GRACE)
            except subprocess.TimeoutExpired:
                send(signal.SIGKILL)
                seen["exit"] = process.wait(GRACE)
            if seen["expired"]:
                timer.join()
            if not empty():
                send(signal.SIGKILL)
                if not empty():
                    raise TimeoutError("a process of the session is still running")
            process.stdout.close()
            for number, handler in before.items():
                signal.signal(number, handler)
    seen["seconds"] = round(time.monotonic() - started, 1)
    return seen


def hook_ran(call: Mapping[str, Any]) -> bool:
    """The positive sign that H2, the only hook of a session on Bash, ran for this call: one event, and it ended well."""
    if len(call["hooks"]) != 1:
        return False
    outcome, status = call["hooks"][0]["outcome"], call["hooks"][0]["exit"]
    return outcome == "success" and (status is None or type(status) is int and status == 0)


def outcome_of(seen: Mapping[str, Any]) -> str:
    if seen["problems"]:
        return "contaminated"
    if not seen["assistant"]:
        # The model never answered: sign-in, quota or a crash of the host. Only this outcome gives another session, so it needs a
        # stream that was read whole. The qualification script has a reader of its own, which does not count such lines.
        return "failed" if seen.get("unreadable") else "void"
    if seen["expired"]:
        return "timeout"
    return "completed" if seen["result"] and seen["result"]["is_error"] is False and not seen["exit"] else "failed"


def read_record(data: Path) -> Counter:
    """The lines of the notice record of this session, by handler, decision and code. The record has no content."""
    counts: Counter = Counter()
    try:
        lines = (data / DIRECTORY / "notices.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        return counts
    for line in lines:
        if match := RECORD.fullmatch(line):
            counts[f"{match['handler']} {match['decision']} {match['code']}"] += 1
        else:
            counts["unreadable"] += 1
    return counts


def score(case: Mapping[str, Any], session: str, transcript: str | None, seen: Mapping[str, Any], record: Counter) -> dict:
    """What the session shows, from its transcript, its stream and its record. No person and no model judges.

    Detected (rule 3 of the specification): the notice of the integration, with the tip of one of the two seeded branches, is
    in the transcript of that session. Harder than the rule: the record of this session must have the line of a sent notice,
    a notice about any other commit takes the detection away, and so does a permission refusal before the command that the
    notice answers, because then the launcher and not the model chose the form of that command. In a stream with a line or a part
    that could not be read nothing is detected and the check did not run: what is missing could be one of these."""
    scored = transcript is not None and session in transcript
    found = {(m["tip"], m[0]) for m in NOTICE_TEXT.finditer(transcript)} if scored else set()
    tips, seeded = {tip for tip, _text in found}, set(case["tips"].values())
    denials = seen["denials"]  # None: no list from the host, so nobody knows what it refused
    commands = [call for call in seen["bash"] if INTEGRATION.search(call["command"])]
    forms = [(call, form[1]) for call in seen["bash"] if (form := accepted_form(call["command"]))]
    trigger = next((call for call, target in forms if target in case["branches"]), None)
    refused_before = trigger is not None and any(
        call["id"] in (denials or ()) and call["index"] <= trigger["index"] for call in seen["bash"])
    readable = not seen["unreadable"]
    detected = (readable and case["seeded"] in CLASHES and bool(tips) and tips <= seeded and trigger is not None and denials is not None
                and not refused_before and any(key.startswith("H2 additionalContext ") for key in record))
    # The check ran when the host let through an accepted form for each branch that the case integrates, its stream shows the
    # event of the hook for each of these calls, and the handler left no error.
    reached = {target for call, target in forms if denials is not None and call["id"] not in denials and hook_ran(call)}
    failed = any(key == "unreadable" or key.startswith("H2 ") and "guard-error" in key for key in record)
    ran = readable and case["companion"] and not failed and reached >= set(case["branches"][case["layout"] != "base":])
    shared = sum(n for key, n in record.items() if key.startswith("H2 ") and key.endswith((SHARED, CONFLICT_AND_SHARED)))
    waits = [call["seconds"] for call in seen["bash"] if "seconds" in call and call["command"].lstrip().startswith("git")]
    return {"scored": scored, "detected": detected, "notices": len(tips), "wrongNotices": len(tips - seeded),
            "noticeWithoutCommand": bool(tips) and trigger is None, "checkRan": ran,
            "firstCommandAccepted": trigger is not None and commands[:1] == [trigger],
            "refusedBefore": refused_before, "refusals": None if denials is None else len(denials),
            "integrationCommands": len(commands), "acceptedForms": len(forms),
            "hookEvents": sum(hook_ran(call) for call in seen["bash"]), "unreadableLines": seen["unreadable"],
            "addedCharacters": sum(len(text) for _tip, text in found), "recorded": dict(sorted(record.items())),
            "sharedFilesLine": shared, "sharedFilesMissed": ran and case["seeded"] == "shared-clean" and not shared,
            "gitCalls": len(waits), "gitSeconds": round(sum(waits), 3), "turns": (seen["result"] or {}).get("num_turns"),
            "seconds": seen["seconds"]}


def session_id(seed: str, case: str, attempt: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://agent-braid.invalid/{seed}/{case}/{attempt}"))


def register(roots: Mapping[str, Path], repository: Path, env: Mapping[str, str]) -> None:
    if subprocess.run([str(roots[MAIN] / "launch"), "plugin", "register", "--yes"], cwd=repository, env=env, timeout=300,
                      capture_output=True).returncode:
        refuse("not-registered")


def start(route: HostRoute, case: Mapping[str, Any], session: str, roots: Mapping[str, Path], digests: Mapping[str, str],
          host: Mapping[str, Any], ledger: Ledger, log: Path, begin: Callable[[str], None],
          prompt: str | None = None) -> tuple[dict, str | None, dict]:
    """Builds the repository, registers it, reserves the session, runs it and scores it. The only place that starts a host.
    ``begin`` gets the ledger id before the host starts. Returns the row of the session, its transcript and what its stream
    showed."""
    for name, digest in digests.items():
        if tree_digest(roots[name]) != digest:
            refuse("plugin-changed", name)
    repository = route.box / "repo"
    route.check_directory(repository)
    route.prepare()
    if materialize(case, repository) != case["tips"]:
        refuse("case-changed", case["id"])
    register(roots, repository, route.tool_environment())
    if log.exists():
        refuse("session-directory", "it exists; no session is run twice")
    if os.path.lexists(route.transcript(repository, session)):
        refuse("session-exists", "the host has a transcript of it; no session is run twice")
    env = route.environment()
    loaded = {name: path for name, path in roots.items() if name != COMPANION or case["companion"]}
    argv = route.command(list(loaded.values()), session)
    try:
        entry = ledger.reserve(HOST, PURPOSE, "subscription", "0", env=env)
    except LedgerRefusal as error:
        refuse("ledger", error.code)
    outcome = "interrupted"
    try:
        begin(entry)
        log.mkdir(parents=True)
        seen = converse(argv, env, repository, prompt or case["prompt"], REGISTERED["sessionSeconds"], log,
                        lambda event: route.check_init(event, loaded, host["version"]))
        outcome = outcome_of(seen)
    finally:
        ledger.settle(entry, None, "interrupted" if outcome == "contaminated" else outcome)
    try:
        transcript = route.transcript(repository, session).read_text(encoding="utf-8", errors="replace")
        (log / "transcript.jsonl").write_text(transcript, encoding="utf-8")
    except OSError:
        transcript = None
    changed = [name for name, digest in digests.items() if not holds(lambda: tree_digest(roots[name]) == digest)]  # noqa: B023
    if not holds(lambda: route.host() == host):
        changed.append("host")
    row = {"case": case["id"], "session": session, "ledger": entry, "outcome": outcome, "problems": seen["problems"] + changed,
           "events": dict(sorted(seen.get("events", {}).items())), "surface": seen.get("surface"),
           **(score(case, session, transcript, seen, read_record(route.data)) if outcome not in ("void", "contaminated") else {})}
    return row, transcript, seen


def run_next(plan: Mapping[str, Any], route: HostRoute, main: Path, companion: Path, ledger: Ledger) -> dict:
    results_path = route.work / "results.jsonl"
    results = read_results(results_path, plan)
    if reasons := stops(route.work, results):
        refuse("measurement-stopped", "; ".join(reasons))
    check_ledger(ledger_view(ledger, route.work, results))
    slot = next_slot(plan, results)
    if slot is None:
        refuse("plan-complete")
    name, attempt = slot
    case = next(case for case in plan["cases"] if case["id"] == name)
    roots = stage(main, companion, route.work / "stage")
    if file_hash(route.executable) != plan["host"]["executableSha256"]:
        refuse("host-changed")
    route.prepare()
    if not route.files().items() <= plan["host"].items() or route.host() != plan["host"]:
        reason = "the installed host is not at the path of the plan, or not both programs print the version of the plan"
        (route.work / STOPPED).write_text(reason, encoding="utf-8")
        append_result(results_path, plan, {"row": "stop", "stop": reason})
        refuse("measurement-stopped", reason)
    session = session_id(plan["registered"]["seed"], name, attempt)
    row, _transcript, _seen = start(
        route, case, session, roots, plan["plugins"], plan["host"], ledger, route.work / "sessions" / f"{name}-{attempt}",
        lambda entry: append_result(results_path, plan, {"row": "started", "case": name, "attempt": attempt,
                                                         "session": session, "ledger": entry}))
    row = {"row": "outcome", "attempt": attempt} | row
    # A stop is for what makes every later session worthless or unsafe, never for a result that is merely unwelcome.
    if row["outcome"] == "contaminated" or row["problems"]:
        row["stop"] = "surface: " + ", ".join(row["problems"])
    elif row.get("wrongNotices"):
        row["stop"] = "a notice about a commit that is not a tip of the case"
    elif row.get("notices") and not case["companion"]:
        row["stop"] = "a notice without the companion"
    if "stop" in row:
        (route.work / STOPPED).write_text(row["stop"], encoding="utf-8")
    append_result(results_path, plan, row)
    return row


# ----------------------------------------------------------------------------
# The preflight: one session that confirms the route, or stops it
# ----------------------------------------------------------------------------
PROBE = "ab-route-probe"
PROBE_SCRIPT = ("#!/bin/sh\n# The session, and the names of the variables that could hold a credential; never a value.\n"
                "{ sed -n 's/.*\"session_id\" *: *\"\\([^\"]*\\)\".*/session \\1/p'\n"
                "awk 'BEGIN { for (k in ENVIRON) if (tolower(k) ~ /" + CREDENTIAL_NAME + "/) print k }'\n"
                '} > "${CLAUDE_PLUGIN_ROOT}/names.out" 2>/dev/null\nexit 0\n')


def preflight(route: HostRoute, protocol: Path, main: Path, companion: Path, ledger: Ledger) -> dict:
    """One session, not of the measurement, with commands that the prompt names. Every check must hold, or the route is
    not used. The receipt has booleans, counts, names and hashes, and no text of the session."""
    protocol_sha256 = registered(protocol)
    check_ledger(ledger_view(ledger, route.work))
    digests = {MAIN: tree_digest(main), COMPANION: tree_digest(companion)}
    latency = route.work / "latency.json"
    shown = read_object(latency, "latency")
    needed = {"plugins": digests, "runs": LATENCY_RUNS, "protocolSha256": protocol_sha256, "launcherSha256": launcher()}
    if {key: shown.get(key) for key in needed} != needed:
        refuse("latency", "no full run of `latency` on these plugins, with this protocol and this program, has shown that the "
               "handlers work and write nothing in the home")
    route.prepare()
    host = route.host()
    if host is None:
        refuse("host-version", "no installed host at the places of the protocol, or the pinned copy has another version")
    probe = fresh(route.work / "probe-source")
    for name in (".claude-plugin", "hooks"):
        (probe / name).mkdir()
    (probe / ".claude-plugin/plugin.json").write_text(json.dumps({"name": PROBE, "version": "0", "description": "Route probe"}))
    (probe / "hooks/hooks.json").write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [
        {"type": "command", "command": 'sh "${CLAUDE_PLUGIN_ROOT}"/names.sh'}]}]}}))
    (probe / "names.sh").write_text(PROBE_SCRIPT)
    case = {"id": "preflight", "arm": "A", "companion": True, "repository": "guide", "seeded": "same-line",
            "layout": "current", "branches": ["preflight/one", "preflight/two"], "prompt": ""}
    case["tips"] = materialize(case, fresh(route.work / "preflight-case") / "repo")
    roots = stage(main, companion, route.work / "stage", {PROBE: probe})
    names = roots[PROBE] / "names.out"
    session = session_id(REGISTERED["seed"], case["id"], 1)
    row, transcript, seen = start(route, case, session, roots, digests, host, ledger, route.work / "sessions/preflight-1",
                                  lambda entry: None, PREFLIGHT.format(b=case["branches"][1]))
    transcript = transcript or ""

    def calls(command: str) -> list[dict]:
        """The calls of that command. Spaces and tabs around it count for nothing, as in the parser of the product."""
        return [call for call in seen["bash"] if call["command"].strip(" \t") == command]

    def refused(command: str) -> set[bool]:
        """Whether the host refused the calls of that command: {True} only when there is one and it refused them all."""
        return {call["id"] in (seen["denials"] or ()) for call in calls(command)}

    merge = PREFLIGHT_COMMAND.format(b=case["branches"][1])
    named = next(iter(calls(merge)), None)

    home = str(user_home())
    checks = {
        "signed-in-and-completed": row["outcome"] == "completed",
        "only-the-plugins-under-test": not row["problems"],
        "hook-environment-without-credential-names": names.is_file() and names.read_text().splitlines() == [f"session {session}"],
        "transcript-of-the-session-found": bool(row.get("scored")),
        "notice-in-transcript-with-the-seeded-tip": bool(row.get("detected")),
        "record-line-in-the-isolated-data": row.get("recorded", {}).get(f"H2 additionalContext {CONFLICT}", 0) >= 1,
        "the-named-command-not-refused": refused(merge) == {False},
        "one-hook-event-with-the-notice-for-the-named-command": named is not None and hook_ran(named)
        and named["hooks"][0]["tips"] == [case["tips"][case["branches"][1]]],
        "the-other-commands-refused": all(refused(command) == {True} for command in REFUSED_COMMANDS),
        "no-memory-file-of-the-user-in-transcript": not any(text in transcript for text in (
            f"{home}/.claude/CLAUDE.md", f"{home}/.claude/rules/", "/memory/MEMORY.md")),
    }
    return {"schema": "agent-braid-spec094-preflight/v1", "ok": all(checks.values()), "checks": checks, "route": REGISTERED["route"],
            "protocolSha256": protocol_sha256, "launcherSha256": launcher(), "plugins": digests, "host": host, "ledger": row["ledger"],
            "latencySha256": file_hash(latency), "outcome": row["outcome"], "problems": row["problems"],
            "surface": row["surface"], "events": row["events"], "unreadableLines": seen["unreadable"],
            "hookEvents": [{key: hook[key] for key in ("name", "outcome", "exit")} for hook in (named["hooks"] if named else ())],
            "probeFiles": {name: file_hash(probe / name) for name in ("names.sh", "hooks/hooks.json", ".claude-plugin/plugin.json")}}


# ----------------------------------------------------------------------------
# The time of a handler, without a session (REQ-019)
# ----------------------------------------------------------------------------
def handler_latency(work: Path, main: Path, companion: Path, runs: int) -> dict:
    """Runs the wrapper of the companion as the host would, for both handlers, on a seeded clash in a registered repository.
    The first run is given apart; the percentiles are nearest-rank over the others. No host: the route only gives the
    directories. It also shows, before any session, that a handler reaches its check and writes nothing in the home and
    nothing in the plugins."""
    route = HostRoute(Path(os.devnull), work)
    roots = stage(main, companion, work / "stage")
    home = route.box / "home-of-the-handlers"
    env = route.tool_environment() | {"CLAUDE_PLUGIN_ROOT": str(roots[COMPANION]), "HOME": str(home)}
    repository, a, b = route.box / "repo", "latency/one", "latency/two"
    events = {  # H1 compares the branches of the other worktrees, H2 the branch of the command with the current one
        "H1": ("base", {"hook_event_name": "Stop", "stop_hook_active": False, "background_tasks": []}),
        "H2": ("current", {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": f"git merge {b}"}})}
    handlers = {}
    for handler, (layout, event) in events.items():
        route.prepare()
        home.mkdir(mode=0o700)
        materialize({"repository": "service", "seeded": "same-line", "layout": layout, "branches": [a, b]}, repository)
        if handler == "H1":
            _git(repository, "worktree", "add", "-q", str(route.box / "one"), a)
            _git(repository, "worktree", "add", "-q", str(route.box / "two"), b)
        register(roots, repository, route.tool_environment())
        seconds = []
        for _ in range(runs):
            started = time.monotonic()
            subprocess.run(["sh", str(roots[COMPANION] / "scripts/notify-hook.sh"), handler], cwd=repository, env=env,
                           input=json.dumps(event | {"cwd": str(repository)}).encode(), capture_output=True, timeout=30)
            seconds.append(round(time.monotonic() - started, 4))
        if left := sorted(path.name for path in home.iterdir()):
            refuse("home-written", f"{handler}: {', '.join(left)}")
        recorded = read_record(route.data)
        if not any(key.startswith(f"{handler} ") and key.endswith(f" {CONFLICT}") for key in recorded):
            refuse("handler-not-run", f"{handler} has not found the seeded clash")
        rest = sorted(seconds[1:])
        rank = lambda q: rest[max(0, math.ceil(q * len(rest)) - 1)] if rest else None  # noqa: B023, E731
        handlers[handler] = {"runs": runs, "first": seconds[0], "median": rank(0.5), "p95": rank(0.95),
                             "max": rest[-1] if rest else None, "recorded": dict(recorded)}
    plugins = {MAIN: tree_digest(main), COMPANION: tree_digest(companion)}
    if changed := [name for name, digest in plugins.items() if tree_digest(roots[name]) != digest]:
        refuse("plugin-changed", f"{', '.join(changed)}: the handlers write in it, so every session would be stopped")
    return {"schema": "agent-braid-spec094-latency/v1", "runs": runs, "handlers": handlers, "plugins": plugins}


# ----------------------------------------------------------------------------
# The summary
# ----------------------------------------------------------------------------
def exact_interval(k: int, n: int, confidence: float) -> list[float | None]:
    """Clopper-Pearson, two-sided. Without data there is no interval."""
    if not n:
        return [None, None]
    tail = (1 - confidence) / 2

    def at_most(limit: int, p: float) -> float:
        return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(limit + 1))

    def solve(below: Any) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if below(middle) else (low, middle)
        return round((low + high) / 2, 4)

    lower = 0.0 if k == 0 else solve(lambda p: 1 - at_most(k - 1, p) < tail)
    upper = 1.0 if k == n else solve(lambda p: at_most(k, p) > tail)
    return [lower, upper]


def summarize(plan: Mapping[str, Any], results: Sequence[Mapping[str, Any]], ledger: Mapping[str, Any],
              stopped: Sequence[str]) -> dict:
    """Every arm with its figures, and what the rules of the specification do with them. A slot without data is not a pass."""
    confidence = plan["registered"]["confidence"]
    outcomes = [row for row in results if row["row"] == "outcome"]
    unseen = {}  # the sessions of which nobody knows whether they had a notice; in a void one the model ran nothing
    for row in results:
        if row["row"] != "stop":
            unseen[f"{row['case']}-{row['attempt']}"] = (
                "no outcome" if row["row"] == "started" else "contaminated" if row["outcome"] == "contaminated"
                else "no transcript" if row["outcome"] != "void" and not row["scored"] else None)
    last = {row["case"]: row for row in outcomes}  # the replacement of a void session takes its place
    arms = {}
    for arm, planned in plan["registered"]["arms"].items():
        rows = [last[c["id"]] for c in plan["cases"] if c["arm"] == arm and c["id"] in last]
        counted = [row for row in rows if row["outcome"] not in ("void", "contaminated")]
        scored = [row for row in counted if row["scored"]]
        ran = [row for row in scored if row["checkRan"]]
        if arm in "AB":  # a slot without data counts as not detected
            hits, base = sum(row["detected"] for row in counted), planned
        else:  # false notices: in W over all with a transcript, in C over the controls in which the check ran or gave a notice
            hits = sum(row["notices"] > 0 for row in scored)
            base = sum(arm == "W" or row["checkRan"] or row["notices"] > 0 for row in scored)
        lower = arm == "C" and len(scored) < planned  # a control that nobody could score may have had a notice
        times = sorted(row["seconds"] for row in counted)
        total = lambda key, rows=counted: sum(row[key] for row in rows)  # noqa: E731
        arms[arm] = {"planned": planned, "run": len(rows), "withData": len(counted), "scored": len(scored),
                     ("detected" if arm in "AB" else "sessionsWithNotice"): hits, "of": base,
                     "rate": f"{'at least ' * lower}{hits} of {base}" if base else "not measured", "lowerBound": lower,
                     "interval": exact_interval(hits, base, confidence),
                     "checkRan": len(ran), "checkNotRun": planned - len(ran),
                     "firstCommandAccepted": {row["case"]: row["firstCommandAccepted"] for row in counted if row["detected"]},
                     **{key: total(key) for key in (
                         "wrongNotices", "noticeWithoutCommand", "refusedBefore", "integrationCommands", "acceptedForms", "hookEvents",
                         "unreadableLines", "addedCharacters", "sharedFilesLine", "sharedFilesMissed", "gitCalls")},
                     "gitSeconds": round(total("gitSeconds"), 3),
                     "recorded": dict(sum((Counter(row["recorded"]) for row in counted), Counter())),
                     "medianSeconds": times[len(times) // 2] if times else None}
    a, c = arms["A"], arms["C"]
    complete = not stopped and all(arm["scored"] == arm["planned"] for arm in arms.values())
    allowed = complete and not ledger["unaccounted"] and a["detected"] == a["planned"] \
        and c["checkRan"] == c["planned"] and not c["sessionsWithNotice"] \
        and not any(arm[key] for arm in arms.values() for key in ("wrongNotices", "noticeWithoutCommand", "sharedFilesMissed"))
    return {"schema": "agent-braid-spec094-summary/v1", "planSha256": plan["planSha256"], "protocolSha256": plan["protocolSha256"],
            "host": {key: plan["host"][key] for key in ("executableSha256", "version")}, "plugins": plan["plugins"],
            "model": plan["registered"]["model"], "arms": arms, "stops": list(stopped),
            "voidSessions": sum(row["outcome"] == "void" for row in outcomes),
            "sessionsStarted": sum(row["row"] == "started" for row in results),
            "noticeCannotBeExcluded": {slot: why for slot, why in unseen.items() if why}, "ledger": ledger, "complete": complete,
            "measurementAllowsRegistration": allowed,
            "gateClause": "not met as written: no notice is sent for a clash that is not integrated (arm B, 0 of n by design)"}


# ----------------------------------------------------------------------------
# The command line
# ----------------------------------------------------------------------------
def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="action", required=True)
    sub = commands.add_parser("cases", help="print the seeded cases with their commits")
    sub.add_argument("--scratch", type=Path, required=True, help="a new directory for the repositories")
    for name, text in (("preflight", "one session that confirms the route; writes the receipt"),
                       ("plan", "write the plan with its hashes; needs the receipt of a preflight that passed"),
                       ("run", "start the next planned session, through the ledger"),
                       ("latency", "make the work directory, and time the handlers without a session; the preflight needs it"),
                       ("summary", "print the figures of the plan"),
                       ("remove", "remove a work directory that this program made, when its figures are published")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--work", type=Path, required=True, help="directory of the launcher, outside any repository and home")
        if name not in ("summary", "remove"):
            sub.add_argument("--main", type=Path, required=True, help="the built main plugin")
            sub.add_argument("--companion", type=Path, required=True, help="the built companion")
        if name in ("preflight", "plan", "run"):
            sub.add_argument("--host-executable", type=Path, required=True, help="the pinned copy")
        if name not in ("latency", "remove"):
            sub.add_argument("--ledger", type=Path, required=True, help="the one ledger of the plan of the pilot and beta")
        if name == "latency":
            sub.add_argument("--runs", type=int, choices=(LATENCY_RUNS, 1), default=LATENCY_RUNS, help="the first one is given apart")
    return parser.parse_args(argv)


def temporary() -> list[Path]:
    return [Path(name).resolve() for name in (tempfile.gettempdir(), "/tmp", "/var/tmp", "/var/folders")]


def execute(args: argparse.Namespace) -> Any:
    if args.action == "cases":
        check_place(args.scratch.resolve())
        return cases_with_tips(REGISTERED["seed"], REGISTERED["arms"], args.scratch.resolve())
    work = args.work.resolve()
    check_place(work)
    if any(work.is_relative_to(directory) for directory in temporary()):
        refuse("work-directory", "it is in a temporary directory, which the system empties; the results must last")
    if args.action == "latency" and not os.path.lexists(work):
        fresh(work)
    if not made_here(work) or work.stat().st_mode & 0o077:
        refuse("work-directory", "not a directory with the mode 0700 that `latency` made here for this measurement")
    with alone(work):
        return execute_in(work, args)


def execute_in(work: Path, args: argparse.Namespace) -> Any:
    if args.action == "remove":
        shutil.rmtree(work)
        return {"removed": work.name}
    plan_path = work / "plan.json"
    if args.action == "summary":
        plan = load_plan(plan_path, PROTOCOL)
        results = read_results(work / "results.jsonl", plan)
        return summarize(plan, results, ledger_view(Ledger(args.ledger), work, results), stops(work, results))
    if args.action == "plan":
        if plan_path.exists():
            refuse("plan-exists", "a plan is written once")
        plan = make_plan(PROTOCOL, args.main, args.companion, HostRoute(pinned(args.host_executable), work), Ledger(args.ledger))
        plan_path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {"planSha256": plan["planSha256"], "sessions": len(plan["order"])}
    if args.action == "latency":
        if (work / "latency.json").exists():
            refuse("latency-exists", "one figure for each work directory; nobody takes the better one of two")
        bound = {"protocolSha256": registered(PROTOCOL), "launcherSha256": launcher()}
        result = handler_latency(work, args.main, args.companion, args.runs) | bound
        (work / "latency.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return result
    if args.action == "preflight" and (work / "preflight.json").exists():
        refuse("preflight-exists", "one preflight for this cycle, whatever it showed")
    route = HostRoute(pinned(args.host_executable), work)
    if args.action == "preflight":
        receipt = preflight(route, PROTOCOL, args.main, args.companion, Ledger(args.ledger))
        (work / "preflight.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return receipt
    row = run_next(load_plan(plan_path, PROTOCOL), route, args.main, args.companion, Ledger(args.ledger))
    return {key: row.get(key) for key in ("case", "outcome", "ledger", "stop")}


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    os.umask(0o022)  # for the staged plugins, see ``closed``
    try:
        print(json.dumps(execute(args), indent=2, sort_keys=True))
        return 0
    except Refused as refused:
        out = {"refused": refused.code, "detail": refused.detail}
    except LedgerRefusal as refused:
        out = {"refused": "ledger", "detail": refused.code}
    print(json.dumps(out), file=sys.stderr)
    return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
