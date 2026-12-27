#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Try the managed settings of docs/pilot/ADMIN_GUIDE.md on a disposable runner and compare the results with the guide.

    python3 scripts/try_managed_settings.py --claude /path/to/claude --output record.json

It runs only on a GitHub-hosted Linux runner, because it writes the managed settings of the whole machine. The examples, the
expected results and the quoted messages all come from the guide. It starts no session and needs no login, so what only a
session shows is listed as not observed. Exit status: 0 the guide is right, 1 it differs, 2 the trial could not run. A command
that fails for another reason during an example, such as the network, counts as a difference. There is a record in every case.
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
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/pilot/ADMIN_GUIDE.md"
POLICY = Path("/etc/claude-code")
URL = "https://github.com/jayanez/agent-braid.git"
TAG, OTHER_TAG = "agent-braid--v0.1.0-alpha.10", "agent-braid--v0.1.0-alpha.9"
COMMIT = "d5d036186f9dd9d551e0acbdc0aaf701175769f8"  # the commit of TAG
OTHER_MARKETPLACE = "https://github.com/anthropics/claude-plugins-official.git"
PLUGIN = "agent-braid@agent-braid"
# The columns of the table of results, in the words of the guide.
COLUMNS = ("Add this tag", "Add another tag", "Add another marketplace", "Install", "Its server",
           "Before: loads", "Before: its server", "Before: user turns it off")
WORDS = ("yes", "no")
ROWS = 11  # of the table. Change it with the table, so that a row cannot get lost
# What the guide says outside the table, in its own words. Each one has a check in `Trial.fact`.
FACTS = {
    "install by name": "Until then `claude plugin install agent-braid@agent-braid` fails, because the marketplace is declared and not yet added.",
    "no hook": "Claude Code lists 0 hooks in it.",
    "full commit": "`ref` can be a full commit instead: adding it with an allow list that names the same commit worked.",
}
NOT_ADDED = "That marketplace has an entry under extraKnownMarketplaces in your settings, but it hasn't been added."
NOT_OBSERVED = (
    "the installation of a plugin that managed settings enable: Claude Code does it when a session starts",
    "whether a hook runs under allowManagedHooksOnly; the package that is tried has no hook",
    "/status, /plugin and the messages inside a session",
    "macOS, server-managed settings and settings delivered by MDM",
)
REFUSED = re.compile(r"enterprise policy|organization's policy|allowed marketplace list|or managed settings|managed by your organization")
WRONG = {"allowManagedHooksOnly": "perhaps"}


def refusal(environ=os.environ, system=None, policy: Path = POLICY) -> str | None:
    """Why this machine is not a disposable runner, or None."""
    if (system or platform.system()) != "Linux":
        return "it runs only on Linux"
    if environ.get("GITHUB_ACTIONS") != "true" or environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or not environ.get("RUNNER_TEMP"):
        return "it runs only on a GitHub-hosted runner"
    if policy.exists() or policy.is_symlink():
        return f"{policy} is already there, and it is never overwritten"
    return None


def after(text: str, start: str, end: str) -> str:
    """The part of the text between these two, where the first must be there."""
    _, found, rest = text.partition(start)
    if not found:
        raise ValueError(f"the guide has no {start.strip()}")
    return rest.split(end, 1)[0]


def read_guide(text: str) -> tuple[list[dict], dict[str, str]]:
    """The examples with their expected results, and the messages that the guide quotes, each with the setting behind it."""
    section = after(text, "\n## Managed settings\n", "\n## ")
    fenced = dict(re.findall(r"^<!-- managed: ([a-z-]+) -->\n```json\n(.*?)^```$", section, re.S | re.M))
    if len(fenced) != section.count("```json"):
        raise ValueError("a JSON block of the section has no name")
    if not fenced:
        raise ValueError("the section has no example")
    table = [[cell.strip() for cell in line.strip("|").split("|")] for line in
             after(section, "<!-- managed results -->\n", "\n\n").splitlines()]
    if not table or tuple(table[0][1:]) != COLUMNS:
        raise ValueError(f"the table of results does not have the columns {COLUMNS}")
    rows = table[2:]
    if not rows:
        raise ValueError("the table of results has no row")
    names = {row[0] for row in rows}
    if "no file" not in names or not len(names) == len(rows) == ROWS:
        raise ValueError(f"the table of results does not have {ROWS} different rows with 'no file' among them")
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
    lines = after(section, "<!-- managed messages -->\n", "\n\n").splitlines()
    messages = dict(found.groups() for line in lines if (found := re.match(r"- `([^`]+)`: `(\w+)`", line)))
    if not messages or len(messages) != len(lines):
        raise ValueError("the section has no message, or a line of the messages has no message and setting")
    for fact, sentence in FACTS.items():
        if sentence not in " ".join(section.split()):
            raise ValueError(f"the section does not say what the check '{fact}' compares: {sentence}")
    return examples, messages


def for_the_trial(text: str) -> str:
    """The example with published releases in place of the placeholders and of the version of the pilot."""
    text = re.sub(r"0\.1\.0-alpha\.\d+", TAG.rpartition("--v")[2], text)
    return text.replace("<tag>", TAG).replace("<another tag>", OTHER_TAG)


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
        self.ran[-1]["output"] = json.dumps(rows)  # without the plugins that are part of Claude Code
        self.ran[-1]["errors"] = [error for row in rows for error in row.get("errors", ())]
        return "yes" if any(row["enabled"] and not row.get("errors") for row in rows) else "no"

    def turned_off(self) -> str:
        """yes if the user can turn the plugin off, and the list then shows it as off."""
        answer = self.asked("plugin", "disable", PLUGIN, "--scope", "user")
        if answer != "yes":
            return answer
        self.plugin()
        try:
            states = [row["enabled"] for row in json.loads(self.ran[-1]["output"])]
        except ValueError:
            return "accepted, and then the plugins could not be listed"
        return "yes" if states == [False] else f"accepted, and then enabled: {states}"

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
        found = [self.asked("plugin", "marketplace", "add", source)]
        for other in (f"{URL}#{OTHER_TAG}", OTHER_MARKETPLACE):
            self.fresh()
            found.append(self.asked("plugin", "marketplace", "add", other))
        self.fresh()
        install = self.asked("plugin", "install", "agent-braid", "--marketplace", source, "--scope", "user")
        listed = self.plugin()
        found += [install if install == listed else f"install {install}, listed {listed}", self.server()]
        self.fresh(saved=True)
        found += [self.plugin(), self.server(), self.turned_off()]
        return dict(zip(COLUMNS, found))

    def fact(self, name: str, install: dict) -> str:
        """What was seen for one of FACTS: "as the guide says", or the output that differs."""
        if name == "install by name":
            deploy("managed-settings.json", install)
            self.fresh()
            code, output = self.run("plugin", "install", PLUGIN, "--scope", "user")
            right = code != 0 and NOT_ADDED in " ".join(output.split())
        elif name == "no hook":
            for content in (None, {"allowManagedHooksOnly": True}):
                deploy("managed-settings.json", content)
                self.fresh(saved=True)
                code, output = self.run("plugin", "details", "agent-braid")
                right = code == 0 and re.findall(r"^\s*Hooks \((\d+)\)", output, re.M) == ["0"]
                if not right:
                    break
        else:
            deploy("managed-settings.json", {"strictKnownMarketplaces": [{"source": "git", "url": URL, "ref": COMMIT}]})
            self.fresh()
            code, output = self.run("plugin", "marketplace", "add", f"{URL}#{COMMIT}")
            if right := code == 0:
                code, output = self.run("plugin", "marketplace", "list", "--json")
                right = code == 0 and [row.get("ref") for row in json.loads(output)] == [COMMIT]
        return "as the guide says" if right else f"exit {code}: {output[-400:]}"

    def invalid(self) -> bool:
        """Whether Claude Code reports a wrong value in the managed file. It reads the file for this and says where it is."""
        self.fresh()
        code, output = self.run("doctor")
        if code:
            raise RuntimeError(f"claude doctor failed: {output}")
        return str(POLICY) in output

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


def compare(examples: list[dict], messages: dict[str, str], facts: dict[str, str]) -> list[str]:
    """Every difference between the guide and what was seen."""
    found, seen = [], set()
    for name, result in facts.items():
        if result != "as the guide says":
            found.append(f"{name}: the guide says: {FACTS[name]} Seen: {result}")
    for example in examples:
        for column, expected in example["expected"].items():
            if example["observed"][column] != expected:
                found.append(f"{example['name']}, {column}: the guide says {expected}, seen: {example['observed'][column]}")
        if example["invalid"]:
            found.append(f"{example['name']}: Claude Code reports a wrong value in the file")
        for command in example["commands"]:
            refused = [command["output"]] if command["exit"] and REFUSED.search(command["output"]) else []
            for text in refused + command.get("errors", []):
                matches = {message for message, setting in messages.items()
                           if setting in (example["content"] or ()) and quoted(message, text)}
                seen |= matches
                if not matches:
                    found.append(f"{example['name']}: the guide does not quote this message for its settings: {text[-400:]}")
    return found + [f"no command printed this message of the guide: {message}" for message in messages if message not in seen]


def attempt(claude: Path, record: dict) -> list[str]:
    """Run the whole trial, put in the record what is seen, and return the differences."""
    if reason := refusal():
        raise RuntimeError(f"refused: {reason}")
    examples, messages = read_guide(GUIDE.read_text(encoding="utf-8"))
    facts: dict[str, str] = {}
    compared = hashlib.sha256(json.dumps([examples, messages, FACTS]).encode()).hexdigest()
    record.update(comparedSha256=compared, system=platform.platform(), facts=facts, examples=examples)
    trial = Trial(claude.resolve(), Path(os.environ["RUNNER_TEMP"]) / "managed-trial")
    record["otherCommands"] = trial.ran
    try:
        trial.install_before()
        record["claudeCode"] = trial.run("--version")[1]
        deploy("managed-settings.json", WRONG)
        if not trial.invalid():
            raise RuntimeError("Claude Code did not report a wrong value, so it does not read the managed file")
        for name in FACTS:
            facts[name] = trial.fact(name, next(example["content"] for example in examples if example["name"] == "install"))
            print(f"{name}: {facts[name]}", flush=True)
        for example in examples:
            deploy(example["file"], example["content"])
            example["commands"] = trial.ran = []
            example["invalid"] = trial.invalid()
            example["observed"] = trial.observe()
            print(example["name"], json.dumps(example["observed"]), flush=True)
    finally:
        deploy("", None)
        shutil.rmtree(trial.work, ignore_errors=True)
    return compare(examples, messages, facts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claude", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    record = {"status": "could not run", "commit": os.environ.get("GITHUB_SHA"), "package": TAG,
              "notObserved": NOT_OBSERVED}
    try:
        differences = attempt(args.claude, record)
    except Exception as error:  # whatever stopped it, nothing was compared, and that is not a difference
        record["error"] = f"{type(error).__name__}: {error}"
        traceback.print_exc()
        print(f"The trial could not run. {record['error']}")
        status = 2
    else:
        record.update(status="differs" if differences else "agrees", differences=differences)
        print("\n".join(["The guide differs from the trial:", *differences] if differences else ["The guide agrees with the trial."]))
        status = 1 if differences else 0
    args.output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())
