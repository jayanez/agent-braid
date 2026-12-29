#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Say whether ``plugin-dist`` holds a release that passes the documented check. It only reads.

    python3 scripts/check_plugin_channel.py
    python3 scripts/check_plugin_channel.py --before-move 0.1.0-alpha.11 --work NEW_DIR

``plugin-dist`` is the branch that an installation without ``--ref`` follows, and no host verifies it. The first command is the one of
``.github/workflows/plugin-channel.yml``: the files of the branch must be those of a release in ``docs/tooling/plugin-releases.json``. The
second is for step 9 of the release runbook: the same check of that release while the branch still has another one.

The list of releases is the one of this checkout, so a change of the release page alone cannot satisfy the check. For the release:

- GitHub says that it is published and immutable;
- the commands of "Check a release before you install it" in ``docs/tooling/NATIVE_PLUGINS.md``, taken from that page, pass with the source
  commit of the list: attestation, every file of the tag, source commit and version;
- the inventory and the commit of the tag are those of the list, and the commit has the files of the branch.

Until the list has its first release there is nothing attested to compare with. Then the branch must still be at the commit of
``until_first_attested``. That passes with a warning which says that the branch is not attested, and only until ``last_day``.

Exit status: 0 passed (read the warning), 1 failed, 2 not checked, because GitHub did not answer or the list is wrong. A release or a branch
that GitHub does not have is a failure. The documented check ends in the same way for a wrong release and for a failed download, so status 1
there can also be a network error: the output of its commands is shown and says which. It needs ``gh`` with a login or ``GH_TOKEN``, Git,
``bash`` and ``shasum``.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RELEASES = ROOT / "docs/tooling/plugin-releases.json"
GUIDE = ROOT / "docs/tooling/NATIVE_PLUGINS.md"
REPO = "jayanez/agent-braid"
PASSED = "the tag is what the workflow attested"
VERSION = r"\d+\.\d+\.\d+(-[a-z]+\.\d+)?"
COMMIT = r"[0-9a-f]{40}"
ENTRY = {"version": VERSION, "sourceCommit": COMMIT, "packageCommit": COMMIT, "inventorySha256": r"[0-9a-f]{64}", "record": r"(docs|specs)/[\w./-]+\.md"}
PENDING = {"version": VERSION, "commit": COMMIT, "last_day": r"\d{4}-\d{2}-\d{2}"}


class Failed(Exception):
    """The branch or the release is not what it should be."""


class NotChecked(Exception):
    """No answer about the branch or the release."""


def _fields(value: Any, patterns: dict[str, str]) -> None:
    if not isinstance(value, dict) or set(value) - {"withdrawn"} != set(patterns) or not all(
            isinstance(value[name], str) and re.fullmatch(pattern, value[name]) for name, pattern in patterns.items()):
        raise NotChecked(f"plugin-releases.json: an entry needs {', '.join(patterns)}, each in its form: {value}")


def load(path: Path = RELEASES) -> dict[str, Any]:
    """The list of releases. It has attested releases or, before the first one, the state until then, and never both."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise NotChecked(f"plugin-releases.json cannot be read: {error}") from error
    if not isinstance(data, dict) or not isinstance(data.get("attested"), list) or set(data) - {"attested", "until_first_attested"}:
        raise NotChecked("plugin-releases.json: it needs the list attested, and may have until_first_attested")
    if bool(data["attested"]) == ("until_first_attested" in data):
        raise NotChecked("plugin-releases.json: until_first_attested is there exactly as long as attested is empty")
    for entry in data["attested"]:
        _fields(entry, ENTRY)
        if entry.get("withdrawn", False) not in (True, False):
            raise NotChecked("plugin-releases.json: withdrawn is true or false")
        if not (ROOT / entry["record"]).is_file():
            raise NotChecked(f"plugin-releases.json: there is no record {entry['record']}")
    if not data["attested"]:
        _fields(data["until_first_attested"], PENDING)
        try:
            date.fromisoformat(data["until_first_attested"]["last_day"])
        except ValueError as error:
            raise NotChecked(f"plugin-releases.json: last_day: {error}") from error
    return data


def api(path: str) -> Any:
    try:
        result = subprocess.run(["gh", "api", f"repos/{REPO}/{path}"], capture_output=True, text=True, timeout=60)
        if "(HTTP 404)" in result.stderr:
            raise Failed(f"GitHub has no {path}")
        if result.returncode:
            raise NotChecked(f"GitHub gave no answer for {path}: {result.stderr.strip()}")
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise NotChecked(f"GitHub gave no answer for {path}: {error}") from error


def tree(commit: str) -> str:
    """The Git tree of a commit: one hash over every path, content and executable bit."""
    return str(api(f"git/commits/{commit}")["tree"]["sha"])


def documented_check(entry: dict[str, str], work: Path) -> None:
    """Run the commands of the guide with the version and the source commit of the list."""
    text = GUIDE.read_text(encoding="utf-8").split("<!-- step: check-release -->\n```sh\n", 1)[1].split("```\n", 1)[0]
    for name, value in (("VERSION", entry["version"]), ("SOURCE", entry["sourceCommit"])):
        text, count = re.subn(rf"^{name}=<.*>$", f"{name}={value}", text, flags=re.M)
        if count != 1:
            raise NotChecked(f"the commands of NATIVE_PLUGINS.md have no line {name}=<...>")
    try:
        result = subprocess.run(["bash", "-c", text], cwd=work, capture_output=True, text=True, errors="replace", timeout=1500)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise NotChecked(f"the documented check did not end: {error}") from error
    if result.returncode or PASSED not in result.stdout.splitlines():
        raise Failed(f"{entry['version']} does not pass the documented check, or GitHub did not answer during it. Its output says which:\n{(result.stdout + result.stderr).strip()[-3000:]}")


def check_release(entry: dict[str, str], work: Path) -> None:
    """Everything that is asked of a release of the list, except that the branch has it."""
    version = entry["version"]
    release = api(f"releases/tags/agent-braid--v{version}")
    if release.get("draft") is not False or release.get("immutable") is not True:
        raise Failed(f"the release of {version} is not published and immutable")
    documented_check(entry, work)
    inventory = hashlib.sha256((work / f"agent-braid-{version}-files.sha256").read_bytes()).hexdigest()
    if inventory != entry["inventorySha256"]:
        raise Failed(f"the inventory of {version} has the SHA-256 {inventory}, and the list has {entry['inventorySha256']}")
    head = subprocess.run(["git", "-C", str(work / "package"), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=60).stdout.strip()
    if head != entry["packageCommit"]:
        raise Failed(f"the tag of {version} is at {head or 'no commit'}, and the list has {entry['packageCommit']}")


def check(data: dict[str, Any], today: date, work: Path, before_move: str | None = None) -> tuple[bool, str]:
    """Whether the result needs no warning, and the result in words. Raises when it does not pass."""
    usable = [entry for entry in data["attested"] if not entry.get("withdrawn")]
    if before_move is not None:
        chosen = [entry for entry in usable if entry["version"] == before_move]
        if len(chosen) != 1:
            raise Failed(f"plugin-releases.json has not exactly one entry for {before_move} that is not withdrawn")
        check_release(chosen[0], work)
        return True, f"{before_move} passed. Its commit is {chosen[0]['packageCommit']}"
    tip = str(api("git/ref/heads/plugin-dist")["object"]["sha"])
    if not data["attested"]:
        pending = data["until_first_attested"]
        if tip != pending["commit"]:
            raise Failed(f"plugin-dist moved to {tip}, and no attested release is in the list. It was at {pending['commit']} ({pending['version']})")
        if today > date.fromisoformat(pending["last_day"]):
            raise Failed(f"plugin-dist still gives {pending['version']}, which is not attested, after {pending['last_day']}. "
                         "Move it to an attested release. To stop offering it instead, read The watch of plugin-dist in the release runbook")
        return False, (f"NOT ATTESTED: plugin-dist gives {pending['version']}, which has no attestation. This run says only that the branch "
                       f"did not move from {tip}. From the day after {pending['last_day']} it fails")
    files = tree(tip)
    same = [entry for entry in usable if tree(entry["packageCommit"]) == files]
    if not same:
        raise Failed(f"plugin-dist is at {tip}, and its files are not those of an attested release of the list that is not withdrawn")
    check_release(same[0], work)
    return True, f"plugin-dist ({tip}) has the files of {same[0]['version']}, which passes the documented check"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Say whether plugin-dist holds a release that passes the documented check.")
    parser.add_argument("--before-move", metavar="VERSION", help="check this release of the list, and not the branch")
    parser.add_argument("--work", type=Path, help="a new directory that keeps the inventory, the source archive and the clone of the tag")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as temporary:
        work = args.work or Path(temporary)
        try:
            if args.work:
                try:
                    args.work.mkdir(mode=0o700)
                except OSError as error:
                    raise NotChecked(f"--work must be a new directory: {error}") from error
            clean, text = check(load(), datetime.now(timezone.utc).date(), work, args.before_move)
            status, level = 0, "notice" if clean else "warning"
        except Failed as error:
            status, level, text = 1, "error", f"FAILED: {error}"
        except NotChecked as error:
            status, level, text = 2, "error", f"NOT CHECKED: {error}"
    print(text, file=sys.stderr if status else sys.stdout)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # One line for the page of the run, and the whole text for its summary.
        print(f"::{level} title=plugin-dist::{text.splitlines()[0]}")
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as file:
                file.write(f"```text\n{text}\n```\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
