#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Install, update and go back with the public tags on one host, and write one JSON record.

    python3 scripts/check_public_tags.py --host codex --host-executable /path/to/codex --version 0.1.0-alpha.10 \\
        --work NEW_DIR --output NEW_FILE.json

``plugin-dist`` moves to a version only when this passed for it on the three hosts, with the update from 0.1.0-alpha.9: one command
for each host. ``qualify_beta_candidate.py`` checks a build before it is published; this script checks what a user gets
after that, with the same profiles, comparison of the data and steps of each host. Everything comes from the public address, without a sign-in: the two
tags are cloned and compared with what the host installed, and the host itself installs by ``install.sh --ref TAG`` of this checkout.

No command starts a session. ``--host-executable`` is the program of the host; nothing looks for one in PATH. Every command gets a new home,
data and temporary directory below ``--work``, and nothing of the environment of the caller. On macOS the host has no Keychain
(``SHIELD`` of the qualification). It has the network, which the public address needs.

``--repository DIR`` is a rehearsal: a local bare repository with the same tags takes the place of the public address, and the host has no
connection to another machine. The record says so, and it is no evidence about the public tags.

Results and exit status are those of the qualification: 0 when every check passed, 1 when one failed, 3 when none failed and one was
not run; 64 when the command was refused, or 2 when an argument has a wrong form, and then there is no record.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import qualify_beta_candidate as qualify  # noqa: E402

SCHEMA = "agent-braid-public-tags/v1"
CHECKS = {
    "tags": ("build", "The two tags are there, and each has the package of its version from a clean source"),
    "fresh-install": ("host", "The installer installs the new version by its tag in a new profile, and one command registers a repository"),
    **{name: qualify.CHECKS[name] for name in ("plugin-status", "host-connection", "update-keeps-data", "installer-update-tag", "rollback-keeps-data",
                                             "installer-rollback", "uninstall-keeps-data")}}


class PublicTags(qualify.Qualification):
    """The update and the rollback of the qualification, with tags in the place of builds."""

    checks = CHECKS

    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__(args)
        if args.repository:
            self.record.hidden.insert(0, (str(args.repository), "<repository>"))

    def profile(self, name: str) -> tuple[qualify.Profile, qualify.NativeHost]:
        profile = qualify.Profile(self.work / name, self.tools, self.args.repository)
        if self.args.repository is None:
            profile.env["GIT_ALLOW_PROTOCOL"] = "file:https"
        return profile, qualify.HOSTS[self.args.host](profile, self.builds, ROOT / "install.sh", self.args.repository)

    def run(self) -> dict:
        self.tools.mkdir()
        (self.tools / "git").symlink_to(shutil.which("git"))
        shield = qualify.SHIELD if self.args.repository else "".join(
            line for line in qualify.SHIELD.splitlines(True) if "network-outbound" not in line)
        qualify.place_host(self.args.host_executable, self.tools, qualify.HOSTS[self.args.host].program, shield)
        if self.record.run("tags", self.tags):
            self.fresh()
            self.stage(self.update_and_rollback)
        for name in CHECKS:
            if name not in self.record.results:
                self.record.put(name, qualify.NOT_RUN, self.stopped or "prerequisite without a pass: tags")
        return self.record.finish()

    def tags(self) -> dict:
        """A clone of each tag, as anybody gets it. The files are what the host must have installed."""
        profile, _driver = self.profile("clones")
        found = {}
        for version, target in self.builds.items():
            profile.command("git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1", "--branch", qualify.tag_of(version),
                            qualify.MARKETPLACE, target)
            commit = profile.git(target, "rev-parse", "HEAD")
            shutil.rmtree(target / ".git")
            package = qualify.check_build(target, qualify.tree_digest(target), version, self.args.platform)
            found[version] = {"tag": qualify.tag_of(version), "commit": commit, "treeSha256": package["treeSha256"],
                              "sourceCommit": package["sourceCommit"]}
        return found

    def fresh(self) -> None:
        held: dict[str, Any] = {}

        def install() -> dict:
            profile, driver = held["place"] = self.profile("fresh")
            package = held["package"] = driver.place(self.args.version)
            registered = profile.plugin(package, "register", "--yes", cwd=profile.repository("app"))
            doctor = profile.plugin(package, "doctor")
            qualify.need(registered["status"] == "registered" and doctor["verdict"] == "ok" and doctor["package"]["status"] == "verified"
                         and doctor["pluginVersion"] == self.args.version, f"doctor says {doctor['verdict']}, version {doctor['pluginVersion']}")
            return {"version": self.args.version, "doctor": doctor["verdict"]}

        def status() -> dict:
            with qualify.connected(held["place"][0], held["package"]) as client:
                names, value = client.tools(), client.call("plugin-status")["result"]
            qualify.need(names == qualify.TOOLS, f"the tools are {names}")
            qualify.need(value["status"] == "configured" and value["pluginVersion"] == self.args.version, f"the status is {value['status']}")
            return {"tools": names, "status": value["status"]}

        self.record.run("fresh-install", install)
        self.record.run("plugin-status", status, after=("fresh-install",))
        self.record.run("host-connection", lambda: held["place"][1].connection(held["package"]), after=("fresh-install",))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--host", type=qualify.host_argument, required=True, help=", ".join(qualify.WRITTEN_HOSTS))
    parser.add_argument("--host-executable", type=Path, required=True, help="the program of the host; never looked for in PATH")
    parser.add_argument("--version", type=qualify.version_argument, required=True, help="the version of the new tag")
    parser.add_argument("--baseline-version", type=qualify.version_argument, default="0.1.0-alpha.9", help="the version to update from and to go back to")
    parser.add_argument("--repository", type=Path, help="a rehearsal with a local bare repository that has the two tags and a HEAD, which OpenCode needs")
    parser.add_argument("--work", type=Path, required=True, help="a new directory for the isolated profiles; several GB")
    parser.add_argument("--keep-work", action="store_true", help="do not delete it at the end")
    parser.add_argument("--output", type=Path, required=True, help="the JSON record, a new file outside --work")
    return parser.parse_args(argv)


def validate(args: argparse.Namespace) -> None:
    """Refuse before anything is written."""
    if args.host == qualify.NO_HOST:
        raise qualify.Refused("this check needs a host")
    args.platform = qualify.this_platform()
    if args.version == args.baseline_version:
        raise qualify.Refused("the version and the baseline version are the same")
    qualify.resolve_inputs(args, ("host_executable", "repository"))
    qualify.check_outputs(args)
    args.source_archive = args.second_build = args.preflight = args.ledger = None  # of the qualification only
    args.build, args.baseline = args.work / f"tag-{args.version}", args.work / f"tag-{args.baseline_version}"


def check(args: argparse.Namespace) -> dict:
    started = datetime.now(timezone.utc)
    args.work.mkdir(mode=0o700)
    try:
        run = PublicTags(args)
        outcome, environment = run.run(), qualify.environment(args)
        if args.repository is None and sys.platform == "darwin":
            environment["host"]["shield"] = "sandbox-exec: no Keychain"
        document = {
            "schema": SCHEMA, **{key: outcome[key] for key in ("status", "exitCode", "counts", "failed", "notRun")},
            "parameters": {"host": args.host, "platform": args.platform, "version": args.version, "baselineVersion": args.baseline_version,
                           "publicTags": args.repository is None, "from": qualify.MARKETPLACE if args.repository is None else "a local repository",
                           "installerSha256": qualify.file_hash(ROOT / "install.sh")},
            "environment": environment, "startedAt": started.isoformat(timespec="seconds"),
            "finishedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checks": outcome["checks"],
            "executionAuthorization": False,
            "limits": [*(["It is a rehearsal with a local repository: it says nothing about the public tags."] if args.repository else []),
                       "A check that was not run is not a pass.",
                       "It is one host on one system, without a model session.",
                       "It is an engineering record of a script: no human observation, approval or release decision."]}
        return json.loads(run.record.hide(json.dumps(document)))
    finally:
        if not args.keep_work:
            shutil.rmtree(args.work, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        validate(args)
        document = check(args)
    except qualify.Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return qualify.EXIT_REFUSED
    return qualify.write_record(args.output, document)


if __name__ == "__main__":
    raise SystemExit(main())
