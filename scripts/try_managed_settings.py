#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Try the managed settings of docs/pilot/ADMIN_GUIDE.md on a disposable runner and compare the results with the guide.

    python3 scripts/try_managed_settings.py --claude /path/to/claude --output record.json

It runs only on a GitHub-hosted Linux runner, because it writes the managed settings of the whole machine. The examples, the
expected results and the quoted messages all come from the guide. It starts no session and needs no login, so what only a
session shows is listed as not observed. Exit status: 0 the guide is right, 1 it differs, 2 the trial could not run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/pilot/ADMIN_GUIDE.md"
POLICY = Path("/etc/claude-code")
URL = "https://github.com/jayanez/agent-braid.git"
TAG, OTHER_TAG = "agent-braid--v0.1.0-alpha.9", "agent-braid--v0.1.0-alpha.8"
OTHER_MARKETPLACE = "https://github.com/anthropics/claude-plugins-official.git"
PLUGIN = "agent-braid@agent-braid"
# The columns of the table of results, in the words of the guide.
COLUMNS = ("Add `<tag>`", "Add another tag", "Add another marketplace", "Install", "Server", "Plugin installed before", "Its server")
WORDS = ("yes", "no")
NOT_OBSERVED = (
    "the installation of a plugin that managed settings enable: Claude Code does it when a session starts",
    "whether a hook runs under allowManagedHooksOnly; the package that is tried has no hook",
    "/status, /plugin and the messages inside a session",
    "macOS, server-managed settings and settings delivered by MDM",
)
REFUSED = re.compile(r"enterprise policy|organization's policy|allowed marketplace list|managed settings")


def refusal(environ=os.environ, system=None, policy: Path = POLICY) -> str | None:
    """Why this machine is not a disposable runner, or None."""
    if (system or platform.system()) != "Linux":
        return "it runs only on Linux"
    if environ.get("GITHUB_ACTIONS") != "true" or environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or not environ.get("RUNNER_TEMP"):
        return "it runs only on a GitHub-hosted runner"
    if policy.exists() or policy.is_symlink():
        return f"{policy} is already there, and it is never overwritten"
    return None


def read_guide(text: str) -> tuple[list[dict], list[str]]:
    """The examples with their expected results, and the messages that the guide quotes."""
    section = text.split("\n## Managed settings\n", 1)[1].split("\n## ", 1)[0]
    fenced = dict(re.findall(r"^<!-- managed: ([a-z-]+) -->\n```json\n(.*?)^```$", section, re.S | re.M))
    if len(fenced) != section.count("```json"):
        raise ValueError("a JSON block of the section has no name")
    head, _, *rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in
                      section.split("<!-- managed results -->\n", 1)[1].split("\n\n", 1)[0].splitlines()]
    if tuple(head[1:]) != COLUMNS:
        raise ValueError(f"the table of results has the columns {head[1:]}")
    examples = []
    for name, *cells in rows:
        if len(cells) != len(COLUMNS) or not set(cells) <= set(WORDS):
            raise ValueError(f"the row {name} has a cell that is not yes or no")
        inline = re.search(r"`(\{.*\})`", name)
        body = inline.group(1) if inline else fenced.pop(name, None)
        if body is None and name != "no file":
            raise ValueError(f"the row {name} has no JSON")
        examples.append({"name": name, "file": "managed-mcp.json" if "`managed-mcp.json`" in name else "managed-settings.json",
                         "content": None if body is None else json.loads(for_the_trial(body)), "expected": dict(zip(COLUMNS, cells))})
    if fenced:
        raise ValueError(f"the table of results has no row for {sorted(fenced)}")
    messages = section.split("<!-- managed messages -->\n", 1)[1].split("\n\n", 1)[0]
    return examples, re.findall(r"^- `([^`]+)`", messages, re.M)


def for_the_trial(text: str) -> str:
    """The example with the published release in place of the placeholder and of the version of the pilot."""
    return re.sub(r"0\.1\.0-alpha\.\d+", TAG.rpartition("--v")[2], text.replace("<tag>", TAG))


def quoted(message: str, output: str) -> bool:
    """Whether the output has this message, where <...> stands for any text."""
    pattern = ".+?".join(re.escape(part) for part in re.split(r"<[^>]+>", for_the_trial(message)))
    return re.search(pattern, " ".join(output.split())) is not None


class Trial:
    def __init__(self, claude: Path, work: Path) -> None:
        self.claude, self.work = claude, work
        self.home, self.saved = work / "home", work / "saved"
        self.ran: list[dict] = []

    def run(self, *arguments: str) -> tuple[int, str]:
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home), "LANG": "C.UTF-8", "DISABLE_AUTOUPDATER": "1",
                       "GIT_TERMINAL_PROMPT": "0", "CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS": "600000"}
        done = subprocess.run([str(self.claude), *arguments], cwd=self.home, env=environment, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
        output = done.stdout.replace(str(self.home), "~").strip()
        self.ran.append({"command": " ".join(("claude", *arguments)), "exit": done.returncode, "output": output[:6000]})
        return done.returncode, output

    def fresh(self, saved: bool = False) -> None:
        shutil.rmtree(self.home, ignore_errors=True)
        if saved:
            subprocess.run(["cp", "-a", str(self.saved), str(self.home)], check=True)
        else:
            self.home.mkdir(parents=True)

    def asked(self, *arguments: str) -> str:
        """yes if the command did it, no if a policy refused it. Any other failure is neither."""
        code, output = self.run(*arguments)
        return "yes" if code == 0 else "no" if REFUSED.search(output) else f"failed with exit {code}"

    def plugin(self) -> str:
        code, output = self.run("plugin", "list", "--json")
        try:
            rows = [row for row in json.loads(output) if row["id"] == PLUGIN]
        except ValueError:
            return f"failed with exit {code}"
        return "yes" if any(row["enabled"] and not row.get("errors") for row in rows) else "no"

    def server(self) -> str:
        code, output = self.run("mcp", "list")
        lines = [line for line in output.splitlines() if line.startswith("plugin:agent-braid:agent-braid")]
        if code or len(lines) > 1:
            return f"failed with exit {code}"
        return "no" if not lines else "yes" if lines[0].endswith("Connected") else f"failed: {lines[0]}"

    def observe(self) -> dict[str, str]:
        """One example, first for a user without the plugin and then for one who installed it before the file was there."""
        source = f"{URL}#{TAG}"
        self.fresh()
        self.run("doctor")
        found = [self.asked("plugin", "marketplace", "add", source)]
        for other in (f"{URL}#{OTHER_TAG}", OTHER_MARKETPLACE):
            self.fresh()
            found.append(self.asked("plugin", "marketplace", "add", other))
        self.fresh()
        install = self.asked("plugin", "install", "agent-braid", "--marketplace", source, "--scope", "user")
        listed = self.plugin()
        found += [install if install == listed else f"install {install}, listed {listed}", self.server()]
        self.fresh(saved=True)
        return dict(zip(COLUMNS, (*found, self.plugin(), self.server())))

    def install_before(self) -> None:
        self.fresh()
        code, output = self.run("plugin", "install", "agent-braid", "--marketplace", f"{URL}#{TAG}", "--scope", "user")
        if code:
            raise RuntimeError(f"the plugin could not be installed without any managed file: {output}")
        shutil.copytree(self.home, self.saved, symlinks=True)


def deploy(name: str, content: dict | None) -> None:
    """Exactly this file is the policy of the machine, owned by root as an administrator would leave it."""
    subprocess.run(["sudo", "-n", "rm", "-rf", str(POLICY)], check=True)
    if content is not None:
        subprocess.run(["sudo", "-n", "install", "-d", "-m", "755", str(POLICY)], check=True)
        subprocess.run(["sudo", "-n", "tee", str(POLICY / name)], input=json.dumps(content, indent=2), text=True, check=True,
                       stdout=subprocess.DEVNULL)


def probe(trial: Trial, examples: list[dict]) -> dict[str, list[dict]]:
    """Commands whose results decide what else the guide can say. Recorded, not compared."""
    commit, git = "fb6db542f547db28df41ea34e7bbe997ed09c81a", {"source": "git", "url": URL}
    install = next(example["content"] for example in examples if example["name"] == "install")
    name = ("plugin", "install", PLUGIN, "--scope", "user")
    probes = {
        "declared": (install, False, (("plugin", "marketplace", "list", "--json"), ("plugin", "list", "--json"), name,
                                      ("plugin", "marketplace", "list", "--json"), ("plugin", "disable", PLUGIN, "--scope", "user"),
                                      ("plugin", "list", "--json"), ("mcp", "list"))),
        "not declared": (None, False, (name,)),
        "enabled only": ({"enabledPlugins": {PLUGIN: True}}, False, (name,)),
        "another tag allowed": ({"strictKnownMarketplaces": [{**git, "ref": OTHER_TAG}]}, True,
                                (("plugin", "list", "--json"), ("mcp", "list"), ("plugin", "marketplace", "update", "agent-braid"))),
        "commit": ({"strictKnownMarketplaces": [{**git, "ref": commit}]}, False,
                   (("plugin", "marketplace", "add", f"{URL}#{commit}"), ("plugin", "marketplace", "list", "--json"))),
        "wrong value": ({"allowManagedHooksOnly": "perhaps"}, False, (("doctor",),)),
        "wrong list": ({"strictKnownMarketplaces": "perhaps"}, False, (("doctor",),)),
        "right value": ({"allowManagedHooksOnly": True}, True, (("doctor",), ("plugin", "details", "agent-braid"))),
    }
    result = {}
    for title, (content, saved, commands) in probes.items():
        trial.ran = []
        deploy("managed-settings.json", content)
        trial.fresh(saved)
        for command in commands:
            trial.run(*command)
        result[title] = trial.ran
    return result


def compare(examples: list[dict], messages: list[str]) -> list[str]:
    """Every difference between the guide and what was seen."""
    found, seen = [], set()
    for example in examples:
        for column, expected in example["expected"].items():
            if example["observed"][column] != expected:
                found.append(f"{example['name']}, {column}: the guide says {expected}, seen: {example['observed'][column]}")
        for command in example["commands"]:
            if command["exit"] and REFUSED.search(command["output"]):
                matches = {message for message in messages if quoted(message, command["output"])}
                seen |= matches
                if not matches:
                    found.append(f"{example['name']}: the guide does not quote this message: {command['output'][:600]}")
    return found + [f"no command printed this message of the guide: {message}" for message in messages if message not in seen]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claude", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if reason := refusal():
        print(f"refused: {reason}", file=sys.stderr)
        return 2
    text = GUIDE.read_text(encoding="utf-8")
    examples, messages = read_guide(text)
    trial = Trial(args.claude.resolve(), Path(os.environ["RUNNER_TEMP"]) / "managed-trial")
    try:
        trial.install_before()
        version = trial.run("--version")[1]
        for example in examples:
            trial.ran = []
            deploy(example["file"], example["content"])
            example["observed"], example["commands"] = trial.observe(), trial.ran
            print(example["name"], json.dumps(example["observed"]), flush=True)
        probes = probe(trial, examples)
    finally:
        deploy("", None)
        shutil.rmtree(trial.work, ignore_errors=True)
    differences = compare(examples, messages)
    record = {"guideSha256": hashlib.sha256(text.encode()).hexdigest(), "commit": os.environ.get("GITHUB_SHA"),
              "claudeCode": version, "system": platform.platform(), "package": TAG, "status": "differs" if differences else "agrees",
              "differences": differences, "notObserved": NOT_OBSERVED, "probes": probes, "examples": examples}
    args.output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n".join(["The guide agrees with the trial."] if not differences else ["The guide differs from the trial:", *differences]))
    return bool(differences)


if __name__ == "__main__":
    sys.exit(main())
