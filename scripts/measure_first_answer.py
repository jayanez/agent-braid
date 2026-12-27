#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Time from the installation command of docs/pilot/GUIDE.md to the first answer of ``analyze-work``, over the network.

The commands are the first block of the guide, read from the page, with its two placeholders filled in and nothing else
changed. They are typed line by line in one interactive shell, in a new home directory. The clock starts at the first of
them, which downloads the installer, and stops when the installed server gives the three pairs that the guide shows.

What is not a person, and is published with the figure: a script types and answers ``y`` at once; the question goes to the
installed server over stdio and not through Claude, so no session, model or choice of tool is in it; Claude Code and Git are
installed before the clock starts, and nobody signs in. Settings that the guide does not give: ``DISABLE_AUTOUPDATER=1``, so
that the version of Claude Code is the named one; ``TERM=dumb`` and a prompt with the exit code, so that the end of a command
is seen; and on macOS a sandbox that keeps the Keychain closed and leaves the network open.

A run that fails is written like the others, and no run is repeated. Exit code: 0 when all runs gave the answer, else 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import qualify_beta_candidate as qualify  # noqa: E402

LINE_SECONDS = 1800
BRANCHES = {"add-discount": "src/cart.py", "add-tax": "src/cart.py", "write-guide": "docs/guide.md"}
REPLACED = ["reading and typing", "opening a session of Claude Code", "the question in words, the model and its choice of the tool"]


def commands(guide: str, commit: str, ref: str) -> list[str]:
    block = re.search(r"^```sh\n(.*?)^```$", guide, re.S | re.M)[1]
    lines = [line for line in block.replace("<commit>", commit).replace("<tag>", ref).splitlines() if line.strip()]
    if len(lines) != 4 or not lines[0].startswith("curl ") or not lines[2].startswith("AB=") or "<" in "".join(lines):
        raise SystemExit("the first block of the guide is not the four commands that this script knows")
    if f"/{commit}/install.sh " not in lines[0] or not lines[1].endswith(f" --ref {ref}"):
        raise SystemExit("the guide names another commit or another tag than --commit and --ref")
    return lines


def expected(guide: str) -> list[str]:
    return re.search(r"<!-- pairs: branches -->\n```text\n(.*?)\n```", guide, re.S)[1].splitlines()


def checked_pairs(value: dict, guide: str) -> list[str]:
    if value["status"] != "ok":
        raise RuntimeError(f"analyze-work answered {value['status']}: {value['summary']}")
    pairs = [f"{item['left']} / {item['right']}: {item['classification']}" for item in value["result"]["report"]["interactions"]]
    if pairs != expected(guide):
        raise RuntimeError(f"the answer is not the one of the guide: {pairs}")
    return pairs


class Shell:
    """One interactive shell on a terminal of its own; ``type`` waits for the next prompt."""

    def __init__(self, argv: list[str], env: dict[str, str], cwd: Path) -> None:
        self.ours, theirs = pty.openpty()
        self.process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=theirs, stdout=theirs, stderr=theirs, start_new_session=True)
        os.close(theirs)
        code = "%?" if "zsh" in argv[-2] else "$?"
        # In two pieces, so that the echo of this line is not taken for a prompt.
        try:
            self.type(f"PS1='@@''{code}@@ '")
        except BaseException:
            self.close()
            raise

    def type(self, line: str, answers: tuple[tuple[str, str], ...] = ()) -> tuple[int, str]:
        os.write(self.ours, line.encode() + b"\n")
        text, left, deadline = b"", list(answers), time.monotonic() + LINE_SECONDS
        while not (end := re.search(rb"@@(\d+)@@ (\x1b\[\?2004h)?$", text)):
            if left and text.endswith(left[0][0].encode()):
                os.write(self.ours, left.pop(0)[1].encode() + b"\n")
            left_seconds = deadline - time.monotonic()
            if left_seconds <= 0 or not select.select([self.ours], [], [], left_seconds)[0]:
                raise RuntimeError(f"no prompt after {LINE_SECONDS} s")
            try:
                more = os.read(self.ours, 65536)
            except OSError:  # Linux says so where macOS gives no bytes
                more = b""
            if not more:
                raise RuntimeError(f"the shell ended: {text[-1500:].decode(errors='replace')}")
            text += more
        return int(end[1]), text[:end.start()].decode(errors="replace").replace("\r\n", "\n")

    def close(self) -> None:
        # A command that never ended is in the group of the shell (zsh here) or in one of its own (bash), and outlives the shell.
        for group in (lambda: os.tcgetpgrp(self.ours), lambda: self.process.pid):
            try:
                if (number := group()) > 1:
                    os.killpg(number, signal.SIGKILL)
            except OSError:  # nothing runs there any more
                pass
        self.process.kill()
        self.process.wait()
        os.close(self.ours)


def repository(place: Path, env: dict[str, str]) -> Path:
    """The small repository of the example of the guide: three branches from ``main``, two of them on one file."""
    place.mkdir(parents=True)

    def git(*arguments: str) -> None:
        subprocess.run(["git", "-c", "user.name=Pilot", "-c", "user.email=pilot@example.invalid", *arguments], cwd=place, env=env,
                       check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    for name in sorted(set(BRANCHES.values())):
        (place / name).parent.mkdir()
        (place / name).write_text("start\n")
    git("add", ".")
    git("commit", "-q", "-m", "Start")
    for branch, name in BRANCHES.items():
        git("switch", "-q", "-c", branch, "main")
        (place / name).write_text(f"{branch}\n")
        git("commit", "-q", "-a", "-m", branch)
    git("switch", "-q", "main")
    return place


def one_run(args: argparse.Namespace, guide: str) -> dict:
    root = Path(tempfile.mkdtemp(prefix="agent-braid-first-answer-")).resolve()
    home, tools = root / "home", root / "tools"
    for path in (home, tools, root / "tmp"):
        path.mkdir(mode=0o700)
    (tools / "claude").symlink_to(args.claude.resolve())
    env = {"HOME": str(home), "TMPDIR": str(root / "tmp"), "PATH": f"{tools}:/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8",
           "TERM": "dumb", "DISABLE_AUTOUPDATER": "1"}
    argv = ["/bin/bash", "-i"]
    if sys.platform == "darwin":
        shield = root / "keychain.sb"
        shield.write_text("".join(line for line in qualify.SHIELD.splitlines(True) if "network-outbound" not in line))
        argv = ["/usr/bin/sandbox-exec", "-f", str(shield), "/bin/zsh", "-i"]
    lines, out, server, shell = commands(guide, args.commit, args.ref), {"answered": False, "seconds": {}}, None, None

    def hide(text: str) -> str:
        return text.replace(str(home), "~").replace(str(root), "<work>")
    try:
        shop = repository(home / "work/shop", env)
        shell = Shell(argv, env, shop)
        started = last = time.monotonic()

        def lap(name: str) -> None:
            nonlocal last
            now = time.monotonic()
            out["seconds"][name], last = round(now - last, 1), now
        for name, line, answers in zip(("downloadInstaller", "install", "setVariable", "register"), lines, ((), (), (), (("[y/N] ", "y"),))):
            code, text = shell.type(line, answers)
            lap(name)
            if code:
                raise RuntimeError(f"{name} ended with {code}: {text[-1500:]}")
        package = home / lines[2].split("~/", 1)[1].removesuffix("/launch")
        server = qualify.Connection(package, env, shop, root / "server.log")
        server.start()
        workspace, = server.call("workspaces")["result"]["workspaces"]
        value = server.call("analyze-work", qualify.work(workspace["workspaceId"], "git", {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(shop), "baseRevision": "main", "operations": [
                {"instanceId": name, "attemptId": f"{name}-1", "dependencies": [], "uncertainPaths": [],
                 "source": {"kind": "commit", "revision": name}} for name in BRANCHES]}))
        lap("startServerAndAsk")
        total = round(last - started, 1)
        out.update(pairs=checked_pairs(value, guide), answered=True, secondsToFirstAnswer=total)
        # The clock has stopped. What follows only says which package answered, and how much was downloaded.
        market = home / ".claude/plugins/marketplaces/agent-braid"
        code, text = shell.type('"$AB" plugin doctor --host claude')
        out["doctor"] = {"exit": code, "verdict": json.loads(text[text.index("{"):text.rindex("}") + 1])["verdict"]}
        out["commitInstalled"] = subprocess.run(["git", "-C", str(market), "rev-parse", "HEAD"], env=env, check=True, capture_output=True,
                                                text=True).stdout.strip()
        out["downloadBytes"] = {"installer": (home / "braid.sh").stat().st_size,
                                "packs": sum(path.stat().st_size for path in (market / ".git/objects/pack").glob("*.pack"))}
        out["installMiBPerSecond"] = round(out["downloadBytes"]["packs"] / 2 ** 20 / out["seconds"]["install"], 1)
        out["isTheExpectedCommit"] = out["commitInstalled"] == args.expect_commit
        if args.build:
            out["isTheBuild"] = qualify.inventory(package, allow_host_markers=True) == qualify.inventory(qualify.plugin_of(args.build))
    except Exception as exc:  # a run that fails is a result too
        out["problem"] = hide(f"{type(exc).__name__}: {exc}")[:2000]
    finally:
        if server:
            server.close()
        if shell:
            shell.close()
        shutil.rmtree(root, ignore_errors=True)
    return out


def version(*argv: str) -> str:
    return subprocess.run(argv, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"}).stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--claude", type=Path, required=True, help="the executable of Claude Code")
    parser.add_argument("--commit", required=True, help="what the guide says as <commit>: the commit of install.sh")
    parser.add_argument("--ref", required=True, help="what the guide says as <tag>: a tag, or the branch of a candidate")
    parser.add_argument("--expect-commit", required=True, help="the commit that --ref must give; for an annotated tag, not the id of the tag object")
    parser.add_argument("--build", type=Path, help="a copy of the build, to compare every installed file")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # They are typed into a shell.
    if not (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", args.ref) and all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (args.commit, args.expect_commit))):
        parser.error("--ref is a plain name, and --commit and --expect-commit are full commit ids")
    if args.runs < 1:
        parser.error("--runs is at least 1")
    path = ROOT / "docs/pilot/GUIDE.md"
    guide = path.read_text(encoding="utf-8")
    record = {"schema": "agent-braid-first-answer/v1", "platform": f"{platform.system()} {platform.machine()}", "system": platform.release(),
              "guideSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "scriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "commit": args.commit, "ref": args.ref, "commands": commands(guide, args.commit, args.ref),
              "claude": version(str(args.claude), "--version"), "git": version("git", "--version"),
              "steps": {"inTheGuide": 6, "typedByTheScript": 4, "replaced": 2}, "replaced": REPLACED, "runs": []}
    for number in range(args.runs):
        record["runs"].append(one_run(args, guide))
        print(json.dumps({"run": number + 1, **record["runs"][-1]}), flush=True)
        times = [run.get("secondsToFirstAnswer") for run in record["runs"]]
        record["slowestSeconds"] = max(times) if None not in times else None
        # After each run, so that a run that hangs does not lose the ones before it.
        args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    good = all(run["answered"] and run.get("isTheExpectedCommit") and run.get("isTheBuild", True) for run in record["runs"])
    print(f"slowest: {record['slowestSeconds']} s; all runs answered with the expected build: {good}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
