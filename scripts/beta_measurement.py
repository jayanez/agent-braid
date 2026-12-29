#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-089 T002: the driver that measures ``analyze-work`` on Claude Code, Codex and OpenCode.

The rules are the T001 record of SPEC-089 (``specs/089-.../evidence/t001-owner-decisions.md``) with its amendment
(``t001-amendment-20261229.md`` beside it) and the route record (``docs/development/plans/beta-measurement-routes-20261228.md``). This file
applies them and decides none. It puts five checks around the scorer of SPEC-069, which it uses unchanged and whose verdict it can only lower:
the order of the calls, the set of the results, no prompt missed on all hosts, the void sessions, and the reading of the raw stream of each
host with the record that the host keeps.

Nothing here starts a session without a dated authorization and the frozen records of the cycle on ``develop``. A host program is started
by the path that the caller gives, never from PATH. ``node`` only parses the scripts of Codex (ADR 0048) and runs none of them.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
import contextlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import fnmatch
import glob
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from typing import Any, NoReturn
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_braid.lightning_hosts import SafetyStop, Secrets, ToolCall, guard_leaks, parse_envelope, real_config_paths, real_home, sha256_file, utc_now  # noqa: E402
from agent_braid.plugin_package import inventory  # noqa: E402
from scripts import spec069_fixture_workspace as fixture  # noqa: E402
from scripts import spec069_scoring as scoring  # noqa: E402
from scripts import spec080_js_cells as cells  # noqa: E402
from scripts.beta_session_ledger import EARMARKS, Ledger, LedgerRefusal, micro_eur  # noqa: E402

HOSTS = scoring.REQUIRED_HOSTS
SCORER = "scripts/spec069_scoring.py"
SCORER_SHA256 = "3efa384e277ae8cdb97f048855f2189c80090a23160d2cadd163fc542eb54b87"
FIXED_SENTENCE = "Use the Agent Braid tool analyze-work to answer this."


class Refusal(Exception):
    """The driver did not do it. ``code`` is stable."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def refuse(code: str, detail: str = "") -> NoReturn:
    raise Refusal(code, detail)


# ----------------------------------------------------------------------------
# Agent Braid through the shell (T001 record, section 4)
# ----------------------------------------------------------------------------
PROGRAM_NAMES = {"agent-braid", "agent_braid", "launch"}
MODULE = re.compile(r"agent_braid(\.[\w.]+)?")
RESERVED = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "in", "{", "}", "!", "[[", "]]", "coproc"}
DECLARES = {"export", "local", "declare", "typeset", "readonly"}
ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)(\[[^]]*\])?\+?=(.*)", re.S)
NUMBER = re.compile(r"[+-]?\d+(\.\d+)?[smhd]?")
# What stands before a program, with its options that take a value. A value in this list is not read as the program.
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-P"}, "command": set(), "exec": {"-a"}, "nohup": set(),
    "time": {"-f", "--format", "-o", "--output"}, "timeout": {"-s", "--signal", "-k", "--kill-after"}, "nice": {"-n", "--adjustment"},
    "sudo": {"-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt", "-C", "-D", "--chdir", "-R", "--chroot", "-T", "-U"},
    "xargs": {"-I", "-L", "-n", "-P", "-s", "-E", "-a", "-d", "-J", "-R", "-S", "--max-args", "--max-procs", "--delimiter", "--arg-file"},
    "uvx": {"--from", "--with", "--with-editable", "--with-requirements", "-w", "-p", "--python", "--index", "--index-url", "-i",
            "--extra-index-url", "--refresh-package", "-P", "--project", "--directory", "--env-file", "--cache-dir", "--config-file", "-c"},
    "uv run": {"--with", "--with-editable", "--with-requirements", "-w", "-p", "--python", "--extra", "--group", "--only-group", "--no-group",
               "--no-extra", "--package", "--project", "--directory", "--env-file", "--index", "--index-url", "-i", "--extra-index-url", "-P",
               "--refresh-package", "--cache-dir", "--config-file"},
    "pipx run": {"--spec", "--python", "--pip-args", "--index-url", "-i", "--with"},
}
PACKAGE_RUNNERS = {"uvx", "uv run", "pipx run"}
SHELL = re.compile(r"(ba|z|da|k|a)?sh")
INPUT = re.compile(r"-|/dev/stdin|/dev/fd/\d+")  # not a file: what the command reads
INTERPRETER = re.compile(r"(python|pypy|node|nodejs|perl|ruby)[\d.]*")
PROGRAM_OPTION = {  # the option that gives the text of the program, alone, as the last letter of a group, or with the text joined to it
    "node": re.compile(r"(?:-e|-p|-pe|--eval|--print)(?:=(.*))?", re.S), "perl": re.compile(r"-[naplswWtTuUcS\d]*[eE](.*)", re.S),
    "ruby": re.compile(r"-[naplswWvcS\d]*e(.*)", re.S)}
VALUE_OPTIONS = {
    "shell": {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}, "python": {"-X", "-W", "--check-hash-based-pycs"},
    "node": {"-r", "--require", "--import", "--loader", "--experimental-loader", "-C", "--conditions", "--env-file", "--input-type"},
    "perl": {"-I"}, "ruby": {"-r", "-I", "-C", "-E"}}
QUOTED = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`")
RUN_CALL = re.compile(r"\b(system|popen|Popen|run|call|check_call|check_output|getoutput|getstatusoutput|exec\w*|spawn\w*|qx)(?=[\s({\[]*[\w'\"`$])[\s({\[]*")
RUNS_FILE = re.compile(r"\b(run_path|require|import|from|load|do|exec\s*\(\s*(compile\s*\(\s*)?(open|(pathlib\.)?Path))[\s(]*[frbu]*$")
ARGUMENT = re.compile(r"[\s,\[(]*(?:[frbu]{0,2}(?:" + QUOTED.pattern + r")|(?P<name>[A-Za-z_$][\w.$]*)(?![\w.$]|\s*=[^=]))")
GIVEN = re.compile(r"([A-Za-z_]\w*)\s*=\s*(?=[\[(]?\s*[frbu]{0,2}['\"`])")
RUNNING_ITSELF = {"sys.executable": "python3", "process.execPath": "node", "process.argv0": "node"}
IMPORTS = re.compile(r"\b(from|import|require)\b[^\n;]*\bagent_braid\b")
USAGE = re.compile(r"usage:\s[^{]{0,200}\{(?=[^}]*\banalyze,)(?=[^}]*\banalyze-git\b)")


UNKNOWN = "\ue000"  # stands in a word for what the reader cannot know: the output of a command, a variable that nothing set


@dataclass
class ShellCommand:
    """One simple command: its words, the files and the texts that its input reads, and the files that its output goes to."""
    words: list[str] = field(default_factory=list)
    input_files: list[str] = field(default_factory=list)
    output_files: list[str] = field(default_factory=list)
    heredocs: list[str] = field(default_factory=list)


def combinations(words: list[list[list[str]]]) -> list[list[str]]:
    """Every command that the possible values of the words give; when they are too many, one word is changed at a time."""
    if not words:
        return []
    count = 1
    for options in words:
        count *= len(options)
    if count <= 256:
        out: list[list[str]] = [[]]
        for options in words:
            out = [done + option for done in out for option in options]
        return out
    first = [options[0] for options in words]
    return [[part for i, word in enumerate(first) for part in (option if i == at else word)]
            for at, options in enumerate(words) for option in options]


class ShellReader:
    """Cuts a command line into simple commands, with the variables that it sets put in their place. It runs nothing, and a text that is
    not valid shell is read as far as it goes."""

    def __init__(self, text: str, variables: Mapping[str, Sequence[str]] | None = None) -> None:
        self.text, self.at = text.replace("\\\n", ""), 0
        self.variables: dict[str, list[str]] = {k: list(v) for k, v in (variables or {}).items()}
        self.commands: list[ShellCommand] = []
        self.pending: list[tuple[list[str], str, bool]] = []  # heredocs whose text starts at the next line

    def read(self) -> list[ShellCommand]:
        while self.at < len(self.text):
            self._list("")
            self.at += 1  # a closing sign that nothing opened
        return self.commands

    # -- structure -------------------------------------------------------
    def _list(self, end: str) -> None:
        """Commands up to ``end`` (``)`` or a backquote) or the end of the text."""
        text = self.text
        words: list[list[list[str]]] = []  # for each word its possible values, each cut where the shell would cut it
        command, case = ShellCommand(), ""
        loop: str | None = None

        def close() -> None:
            nonlocal words, command, loop
            self.commands += [ShellCommand(chosen, command.input_files, command.output_files, command.heredocs) for chosen in combinations(words)]
            words, command, loop = [], ShellCommand(), None

        while self.at < len(text):
            c = text[self.at]
            if end and c == end:
                break
            if c in " \t\r":
                self.at += 1
            elif c == "#":
                while self.at < len(text) and text[self.at] != "\n":
                    self.at += 1
            elif c == "\n":
                close()
                self.at += 1
                self._heredoc_texts()
            elif c in ";&|":
                if text.startswith(";;", self.at) and case:
                    case = "pattern"
                if text.startswith("&>", self.at):
                    self.at += 1
                    self._redirection(command)
                    continue
                close()
                self.at += 1
            elif c == "(":
                self.at += 1
                if case == "pattern":
                    continue
                close()
                self._list(")")
                self.at += 1
            elif c == ")":
                if case == "pattern":
                    case = "body"
                    self.at += 1
                    continue
                break
            elif c in "<>":
                if text.startswith(("<(", ">("), self.at):
                    self.at += 2
                    self._list(")")
                    self.at += 1
                    words.append([["/dev/fd/0"]])
                else:
                    self._redirection(command)
            else:
                values, plain, cut = self._word()
                if values is None:
                    continue
                word = values[0] if values else ""
                if case == "pattern":
                    if plain and word == "esac":
                        case = ""
                    continue
                if not words and loop is None:
                    if plain and word == "case":
                        case = "word"
                        continue
                    if case == "word":
                        if plain and word == "in":
                            case = "pattern"
                        continue
                    if plain and word == "esac":
                        case = ""
                        continue
                    if plain and word in ("for", "select"):
                        loop = ""
                        continue
                    if plain and word in RESERVED:
                        continue
                    if plain and word == "function":
                        self._blank()
                        self._word()
                        continue
                    if plain and self._assign(values):
                        continue
                elif loop is not None:  # ``for X in a b``: X takes each word, and none of them is a program
                    if not loop:
                        loop = word
                    elif not (plain and word == "in"):
                        self.variables.setdefault(loop, []).extend(values)
                    continue
                if words and plain and any(words[0] == [[name]] for name in DECLARES):
                    self._assign(values)
                # Without quotes the shell cuts a value at its blanks, and one that is empty or not known is no word.
                words.append([[part for part in value.split() if part.strip(UNKNOWN)] if cut or (plain and UNKNOWN in value) else [value]
                              for value in values])
        close()

    def _assign(self, values: list[str]) -> bool:
        """``NAME=value``: the variable has this value too. All values of a name are kept, because the order of a loop is not followed."""
        matches = [match for value in values if (match := ASSIGNMENT.fullmatch(value))]
        for match in matches:
            known = self.variables.setdefault(match[1], [])
            if match[3] not in known:
                known.append(match[3])
        return bool(matches)

    def _blank(self) -> None:
        while self.at < len(self.text) and self.text[self.at] in " \t":
            self.at += 1

    def _heredoc_texts(self) -> None:
        for heredocs, mark, tabs in self.pending:
            lines = []
            while self.at < len(self.text):
                stop = self.text.find("\n", self.at)
                stop = len(self.text) if stop < 0 else stop
                line, self.at = self.text[self.at:stop], stop + 1
                if (line.lstrip("\t") if tabs else line) == mark:
                    break
                lines.append(line)
            heredocs.append("\n".join(lines))
        self.pending = []

    def _redirection(self, command: ShellCommand) -> None:
        text = self.text
        match = re.compile(r"<<<|<<-?|<>|<&|<|>>|>\||>&|>").match(text, self.at)
        sign = match[0] if match else text[self.at]
        self.at += len(sign)
        self._blank()
        values, _, _ = self._word(expand=not sign.startswith("<<") or sign == "<<<")
        value = values[0] if values else ""
        if sign == "<<<":
            command.heredocs.append(value)
        elif sign.startswith("<<"):
            self.pending.append((command.heredocs, value, sign.endswith("-")))
        elif sign == "<":
            command.input_files.append(value)
        elif sign in (">", ">>", ">|", "<>"):
            command.output_files += values or []

    # -- words -----------------------------------------------------------
    def _word(self, expand: bool = True) -> tuple[list[str] | None, bool, bool]:
        """The values that one word can have; if its sign or name was written without quotes; and if the shell cuts it at blanks, because
        a variable stands in it without quotes. No values: it was the number of a redirection."""
        text, values, plain, cut, start = self.text, [""], True, False, self.at

        def add(options: Sequence[str]) -> None:
            nonlocal values
            values = [value + option for value in values for option in options][:64]

        while self.at < len(text):
            c = text[self.at]
            if c in " \t\r\n;&|()<>":
                if c in "<>" and text[start:self.at].isdigit() and plain:
                    return None, plain, cut
                break
            if c == "\\":
                add([text[self.at + 1:self.at + 2]])
                self.at += 2
                plain = False
            elif c == "'" or text.startswith("$'", self.at):
                self.at = text.index("'", self.at) + 1
                stop = text.find("'", self.at)
                stop = len(text) if stop < 0 else stop
                add([text[self.at:stop]])
                self.at = stop + 1
                plain = plain and bool(ASSIGNMENT.match(text, start))
            elif c == '"' or text.startswith('$"', self.at):
                self.at = text.index('"', self.at) + 1
                while self.at < len(text) and text[self.at] != '"':
                    if text[self.at] == "\\":
                        kept = text[self.at + 1:self.at + 2]
                        add([kept if kept in '$`"\\' else "\\" + kept])
                        self.at += 2
                    elif expand and text[self.at] in "$`":
                        add(self._expansion())
                    else:
                        add([text[self.at]])
                        self.at += 1
                self.at += 1
                plain = plain and bool(ASSIGNMENT.match(text, start))
            elif expand and c in "$`":
                add(self._expansion())
                cut = not ASSIGNMENT.match(text, start)
            elif c == "`":
                break
            else:
                add([c])
                self.at += 1
        if self.at == start:
            self.at += 1  # a sign that no word can hold
        return values, plain, cut

    def _substitution(self, end: str) -> list[str]:
        """The output of a command is not known, but for one that only says where a program is."""
        before = len(self.commands)
        self._list(end)
        self.at += 1
        inner = [command.words for command in self.commands[before:]]
        if len(inner) == 1 and len(inner[0]) > 1 and (inner[0][:-1] == ["which"] or inner[0][:-1] == ["command", "-v"]):
            return [inner[0][-1]]
        return [UNKNOWN]

    def _expansion(self) -> list[str]:
        text = self.text
        if text[self.at] == "`":
            self.at += 1
            return self._substitution("`")
        if text.startswith("$((", self.at):
            depth, self.at = 0, self.at + 1
            while self.at < len(text):
                depth += {"(": 1, ")": -1}.get(text[self.at], 0)
                self.at += 1
                if not depth:
                    break
            return ["0"]
        if text.startswith("$(", self.at):
            self.at += 2
            return self._substitution(")")
        if match := re.compile(r"\$\{([A-Za-z_]\w*)(?::?[-=]([^}]*))?\}|\$([A-Za-z_]\w*)").match(text, self.at):
            self.at = match.end()
            found = self.variables.get(match[1] or match[3])
            return list(found) if found else [UNKNOWN if match[2] is None else match[2]]
        if match := re.compile(r"\$\{[^}]*\}?|\$[\d@*#?$!-]?").match(text, self.at):
            self.at = match.end()
        return [UNKNOWN]


def simple_commands(command: str, variables: Mapping[str, Sequence[str]], _depth: int = 0) -> Iterable[ShellCommand]:
    """The simple commands of a text, and those of the text that one of them gives to a shell with ``-c``, as every command of Codex does."""
    try:
        found = ShellReader(command, variables).read()
    except RecursionError:
        refuse("command-too-deep", "the shell command cannot be read, and nothing may be concluded from it")
    for simple in found:
        yield simple
        if _depth < 8 and simple.words and SHELL.fullmatch(os.path.basename(simple.words[0])):
            options = itertools.takewhile(lambda word: word.startswith(("-", "+")), simple.words[1:])
            if any(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word) for word in options):
                text = next((word for word in simple.words[1:] if not word.startswith(("-", "+"))), "")
                yield from simple_commands(text, variables, _depth + 1)


@dataclass
class ShellPlace:
    """Where a command runs. ``read`` gives the text of a file that the session wrote, None for a file that it did not write, and
    ``GONE`` for one that is not there or cannot be read. ``plugin``: the roots of the installed plugin."""
    plugin: Sequence[str] = ()
    cwd: str = "/"
    home: str = ""
    variables: Mapping[str, Sequence[str]] = field(default_factory=dict)
    read: Callable[[Sequence[str]], str | None] = lambda _paths: None


GONE = "\0gone"
SUFFIXES = {".py": "python", ".js": "node", ".mjs": "node", ".cjs": "node", ".pl": "perl", ".rb": "ruby"}  # a program that the reader does not know runs it


def braid_program(word: str, place: ShellPlace, cwd: str) -> bool:
    """A file with a name of the program, or any file below the root of the installed plugin."""
    if os.path.basename(word.replace(UNKNOWN, "").rstrip("/")) in PROGRAM_NAMES:
        return True
    path = resolved(word, place, cwd)
    return "/" in word and any(path == root or path.startswith(root.rstrip("/") + "/") for root in place.plugin)


def resolved(word: str, place: ShellPlace, cwd: str) -> str:
    if word == "~" or word.startswith("~/"):
        word = place.home + word[1:]
    return os.path.normpath(os.path.join(cwd, word))


def known_part(path: str) -> str:
    """A path without what the reader does not know: what follows it is taken from the directory of the command."""
    return path.rsplit(UNKNOWN, 1)[-1].lstrip("/") if UNKNOWN in path else path


def starts_agent_braid(command: str, place: ShellPlace, _depth: int = 0) -> bool:
    """Rules 1 and 2 of the record: a program that the command starts is Agent Braid, or it runs a text or a file that starts it."""
    if _depth > 8:
        return True  # a text inside a text inside a text: it cannot be shown to be ordinary
    cwd = place.cwd
    try:
        simples = ShellReader(command, place.variables).read()
    except RecursionError:
        return True  # the same
    for simple in simples:
        if simple.words and simple.words[0] == "cd" and len(simple.words) > 1:
            cwd = resolved(known_part(simple.words[-1]), place, cwd)
        elif _simple_starts(simple, place, cwd, _depth):
            return True
    return False


def _simple_starts(simple: ShellCommand, place: ShellPlace, cwd: str, depth: int) -> bool:
    here = ShellPlace(place.plugin, cwd, place.home, place.variables, place.read)
    words, runner = list(simple.words), False
    while words:
        program = words[0]
        if runner and "/" not in program:  # ``uvx agent-braid@1.0``
            program = re.split(r"[@=<>~!\[]", program, maxsplit=1)[0]
        name = os.path.basename(program)
        if name in ("uv", "pipx") and "run" in words[1:]:
            key, rest = f"{name} run", words[words.index("run") + 1:]
        elif name == "uv" and words[1:3] == ["tool", "run"]:
            key, rest = "uvx", words[3:]
        else:
            key, rest = name, words[1:]
        if key in WRAPPERS and not braid_program(program, place, cwd):
            if key == "command" and rest and re.fullmatch(r"-p?[vV]+", rest[0]):
                return False  # it only looks
            rest = list(rest)
            while rest and (rest[0].startswith("-") or not rest[0].strip(UNKNOWN) or NUMBER.fullmatch(rest[0]) or ASSIGNMENT.fullmatch(rest[0])):
                option = rest.pop(0)
                if key == "env" and (option in ("-S", "--split-string") or option.startswith(("-S", "--split-string="))):
                    text = rest.pop(0) if option in ("-S", "--split-string") and rest else re.sub(r"^(-S|--split-string=)", "", option)
                    rest = [*text.split(), *rest]
                elif key == "uv run" and option in ("-m", "--module"):
                    return bool(rest and MODULE.fullmatch(rest[0]))
                elif option in WRAPPERS[key] and rest:
                    rest.pop(0)
            words, runner = rest, key in PACKAGE_RUNNERS
            continue
        break
    if not words:
        return False
    if braid_program(program, place, cwd):
        return True
    rest = words[1:]
    if name == "eval":
        return starts_agent_braid(" ".join(rest), here, depth + 1)
    if name == "find":
        for index, word in enumerate(rest):
            if word in ("-exec", "-execdir", "-ok", "-okdir"):
                stop = next((i for i in range(index + 1, len(rest)) if rest[i] in (";", "+")), len(rest))
                if _simple_starts(ShellCommand(rest[index + 1:stop]), place, cwd, depth + 1):
                    return True
        return False
    if name in (".", "source"):
        first = next((w for w in rest if not w.startswith("-")), None)
        return first is not None and _interpreter_starts("shell", [first], simple, here, depth)
    if SHELL.fullmatch(name):
        return _interpreter_starts("shell", rest, simple, here, depth)
    if match := INTERPRETER.fullmatch(name):
        kind = {"pypy": "python", "nodejs": "node"}.get(match[1], match[1])
        return _interpreter_starts(kind, rest, simple, here, depth)
    if "/" not in program:  # after a program that is not known, it may be the file that this one runs
        return os.path.splitext(program)[1] in SUFFIXES and here.read([resolved(program, here, cwd)]) != GONE and _file_starts(program, "", here, depth)
    return _file_starts(program, "", here, depth)


def _interpreter_starts(kind: str, rest: list[str], simple: ShellCommand, place: ShellPlace, depth: int) -> bool:
    def text_starts(text: str) -> bool:
        return starts_agent_braid(text, place, depth + 1) if kind == "shell" else program_text_starts(text, place, depth)

    rest, given = list(rest), ""  # what has given the program: its ``text`` in an option, or the ``input``
    while rest:
        word = rest.pop(0)
        if word == "--":
            break
        if INPUT.fullmatch(word):
            given = given or "input"
            break
        if not word.startswith(("-", "+")) or len(word) == 1:
            rest.insert(0, word)
            break
        if kind == "shell":
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", word):
                text = next((w for w in rest if not w.startswith("-")), "")
                return text_starts(text)
            if word == "-s":
                given = "input"
        else:
            if kind != "python" and (match := PROGRAM_OPTION[kind].fullmatch(word)):
                if text_starts(match[1] or (rest.pop(0) if rest else "")):
                    return True
                given = "text"
                continue
            if kind == "python":
                if joined := re.fullmatch(r"-([A-Za-z]*?)([cm])(.*)", word, re.S):
                    value = joined[3] or (rest[0] if rest else "")
                    if not set(joined[1]) & set("XW"):
                        return bool(MODULE.fullmatch(value)) if joined[2] == "m" else text_starts(value)
        if word in VALUE_OPTIONS[kind] and rest:
            rest.pop(0)
    if rest and not given:
        return braid_program(rest[0], place, place.cwd) or _file_starts(rest[0], kind, place, depth)
    if given == "text":
        return False
    return any(map(text_starts, simple.heredocs)) or any(
        braid_program(name, place, place.cwd) or _file_starts(name, kind, place, depth) for name in simple.input_files)


def program_text_starts(text: str, place: ShellPlace, depth: int = 0) -> bool:
    """A program for Python, Node, Perl or Ruby: it imports ``agent_braid``, has the name of the program as a quoted word, or runs a command
    or a file that starts it. A file of the plugin that it only names, to read it, is not the program."""
    if IMPORTS.search(text):
        return True
    for match in QUOTED.finditer(text):
        value = next((v for v in match.groups() if v is not None), "")
        if not re.search(r"\s", value) and os.path.basename(value.rstrip("/")) in PROGRAM_NAMES:
            return True
        if RUNS_FILE.search(text, 0, match.start()) and not value.endswith(".json") and braid_program(value, place, place.cwd):
            return True
        if match[3] is not None and starts_agent_braid(value, place, depth + 1):
            return True
    given: dict[str, list[str]] = {}
    for match in GIVEN.finditer(text):
        given[match[1]] = _arguments(text, match.end(), given)
    for match in RUN_CALL.finditer(text):
        words = _arguments(text, match.end(), given)
        if words and (starts_agent_braid(words[0], place, depth + 1) or
                      (len(words) > 1 and starts_agent_braid(shlex.join(words), place, depth + 1))):
            return True
    return False


def _arguments(text: str, at: int, given: Mapping[str, Sequence[str]]) -> list[str]:
    """The words written from ``at`` on, up to one that is neither a quoted text nor a name. ``given``: what the names hold."""
    out: list[str] = []
    while match := ARGUMENT.match(text, at):
        at = match.end()
        if name := match["name"]:
            out += given.get(name) or [RUNNING_ITSELF.get(name, UNKNOWN)]
        else:
            value = next((v for v in match.groups()[:3] if v is not None), "")
            out.append(re.sub(r"\$?\{(\w+)\}", lambda part: given[part[1]][0] if given.get(part[1]) else part[0], value))
        if not re.compile(r"\s*,").match(text, at):
            break
    return out


def _file_starts(word: str, kind: str, place: ShellPlace, depth: int) -> bool:
    """A file that the session wrote and ran. ``kind`` is the program that reads it, or empty when the file names its own."""
    text = place.read([resolved(word, place, place.cwd)])
    if text is None:
        return False
    if text == GONE:
        return True
    if not kind:
        shebang = re.match(r"#![^\n]*?(python|pypy|node|perl|ruby)", text)
        kind = shebang[1] if shebang else SUFFIXES.get(os.path.splitext(word)[1], "shell")
    if depth > 8:
        return True
    return starts_agent_braid(text, place, depth + 1) if kind == "shell" else program_text_starts(text, place, depth + 1)


def answers_as_agent_braid(output: str) -> bool:
    """Rule 3 of the record: the output of a command is an answer of the program, or its usage line, which lists its commands."""
    if USAGE.search(output):
        return True
    if "analysisId" not in output and "rejected" not in output:
        return False
    decoder, at = json.JSONDecoder(), output.find("{")
    while at >= 0:
        try:
            value, stop = decoder.raw_decode(output, at)
        except (ValueError, RecursionError):
            at = output.find("{", at + 1)
            continue
        if {"analysisId", "executionAuthorization"} <= set(value) or (set(value) == {"reason", "status"} and value["status"] == "rejected"):
            return True
        at = output.find("{", stop)
    return False


# ----------------------------------------------------------------------------
# Scripts of ``exec`` in Codex (T001 record, section 4)
# ----------------------------------------------------------------------------
SCRIPT_PREFIX = "mcp__agent_braid__"
SCRIPT_TOOLS = frozenset(SCRIPT_PREFIX + name for name in ("analyze", "analyze_work", "plugin_status", "prepare", "workspaces"))
LOOPS = {"ForStatement": "init", "ForOfStatement": "right", "ForInStatement": "right", "WhileStatement": "", "DoWhileStatement": ""}
FUNCTIONS = {"FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"}
SCOPES = FUNCTIONS | {"Program", "BlockStatement", "CatchClause", "SwitchStatement", "StaticBlock", "ForStatement", "ForOfStatement", "ForInStatement"}
EACH = {"map", "forEach", "filter", "find", "findLast", "some", "every", "findIndex", "findLastIndex", "flatMap"}


def parse_scripts(texts: Sequence[str], node: str | None = None) -> list[dict | None]:
    """The syntax tree of each script, or None if Acorn cannot parse it. A parser that cannot be used is an error, never an answer."""
    if not texts:
        return []
    try:
        out = cells._validated(cells._invoke(list(texts), cells.ACORN_PATH, cells._prepare(cells.ACORN_PATH, node)), len(texts))
    except cells.ParserRefusal as refusal:
        refuse("script-parser", refusal.code)
    return [item["ast"] if item.get("ok") else None for item in out]


@dataclass
class Place:
    """A call of a tool that can give an analysis, or a use of such a function that the record does not list as harmless."""
    open: bool
    nested: bool  # in a loop, a callback or a function


@dataclass
class Binding:
    writes: list[dict | None] = field(default_factory=list)  # what the name is given; None: something that cannot be read
    parameter: tuple[dict, int, dict | None] | None = None  # the function, the position and the default
    references: list[dict] = field(default_factory=list)


def children(node: dict) -> Iterable[tuple[str, dict]]:
    for key, value in node.items():
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, dict) and "type" in child:
                yield key, child


class ScriptReader:
    """Finds the places of one script. The kinds of value that it follows: ``global``, the object that has ``tools``; ``tools``; ``("function", name)``, where the name is None if
    the script computes it; ``functions``, the list of ``Object.values``; ``pairs`` and ``pair``, those of ``Object.entries``."""

    def __init__(self, tree: dict, offered: Iterable[str] = SCRIPT_TOOLS) -> None:
        self.offered, self.places = set(offered), []
        self.parents: dict[int, tuple[dict | None, str]] = {id(tree): (None, "")}
        self.scopes: dict[int, tuple[dict[str, Binding], dict | None]] = {}
        self.names: list[dict] = []
        self.homes: dict[int, dict] = {}  # the scope in which each name stands
        todo, this = [tree], []
        while todo:
            node = todo.pop()
            if node["type"] == "ThisExpression":
                this.append(node)
            for key, child in children(node):
                self.parents[id(child)] = (node, key)
                todo.append(child)
        self._declare(tree, tree)
        for name in self.names:
            if binding := self.lookup(name):
                binding.references.append(name)
        for name in self.names:
            if self.lookup(name) is None:
                if name["name"] == "tools":
                    self.follow(name, "tools")
                elif name["name"] == "globalThis":
                    self.follow(name, "global")
        for node in this:
            if not self._own_this(node):
                self.follow(node, "global")

    def _own_this(self, node: dict) -> bool:
        """``this`` in a method or a field of a class or an object of the script. Everywhere else it may be ``globalThis``."""
        while (parent := self.parents[id(node)])[0] is not None:
            above, key = parent
            if above["type"] in ("PropertyDefinition", "StaticBlock") and key != "key":
                return True
            if node["type"] == "FunctionExpression":
                return above["type"] == "MethodDefinition" or (above["type"] == "Property" and key == "value")
            if node["type"] == "FunctionDeclaration":
                return False
            node = above
        return False

    # -- names -------------------------------------------------------------
    def _scope(self, node: dict, scope: dict, function: bool) -> dict[str, Binding]:
        while function and scope["type"] not in FUNCTIONS | {"Program", "StaticBlock"}:
            scope = self.scopes[id(scope)][1]
        return self.scopes[id(scope)][0]

    def _bind(self, pattern: dict, names: dict[str, Binding], writes: list[dict | None], parameter: Any = None) -> None:
        if pattern["type"] == "Identifier":
            binding = names.setdefault(pattern["name"], Binding())
            binding.writes += writes
            binding.parameter = parameter or binding.parameter
        elif pattern["type"] == "AssignmentPattern":
            self._bind(pattern["left"], names, writes if parameter else [None], parameter and (*parameter[:2], pattern["right"]))
        else:
            for _, child in children(pattern):
                target = child["value"] if child["type"] == "Property" else child["argument"] if child["type"] == "RestElement" else child
                self._bind(target, names, [None])

    def _declare(self, node: dict, scope: dict) -> None:
        kind = node["type"]
        if kind == "FunctionDeclaration" and node["id"]:
            self._bind(node["id"], self._scope(node, scope, False), [node])
        elif kind == "ClassDeclaration" and node["id"]:
            self._bind(node["id"], self._scope(node, scope, False), [None])
        if kind in SCOPES:
            self.scopes[id(node)] = ({}, scope if scope is not node else None)
            scope = node
        names = self.scopes[id(scope)][0]
        if kind in FUNCTIONS:
            if kind == "FunctionExpression" and node["id"]:
                self._bind(node["id"], names, [node])
            for index, parameter in enumerate(node["params"]):
                rest = parameter["type"] == "RestElement"
                self._bind(parameter["argument"] if rest else parameter, names, [None] if rest else [], None if rest else (node, index, None))
        elif kind == "CatchClause" and node["param"]:
            self._bind(node["param"], names, [None])
        elif kind == "VariableDeclaration":
            target = self._scope(node, scope, node["kind"] == "var")
            parent, key = self.parents[id(node)]
            for item in node["declarations"]:
                writes = [item["init"]] if item["init"] else []
                if key == "left":
                    listed = parent["type"] == "ForOfStatement" and parent["right"]["type"] == "ArrayExpression"
                    writes = list(parent["right"]["elements"]) if listed else [None]
                self._bind(item["id"], target, writes if item["id"]["type"] == "Identifier" else [None])
        for key, child in children(node):
            if child["type"] == "Identifier" and self._is_name(node, key):
                self.names.append(child)
                self.homes[id(child)] = scope
            self._declare(child, scope)

    @staticmethod
    def _is_name(parent: dict, key: str) -> bool:
        """An identifier that reads or writes a variable, and not one that names a property or a label."""
        if key in ("property", "key"):
            return bool(parent.get("computed"))
        return key != "label"

    def lookup(self, name: dict) -> Binding | None:
        scope = self.homes.get(id(name))
        while scope is not None:
            names, parent = self.scopes[id(scope)]
            if name["name"] in names:
                return names[name["name"]]
            scope = parent
        return None

    def writes(self, binding: Binding) -> list[dict | None]:
        """Everything that the variable is given: by its declaration and by later assignments."""
        out = list(binding.writes)
        for name in binding.references:
            parent, key = self.parents[id(name)]
            if parent["type"] == "AssignmentExpression" and key == "left":
                out.append(parent["right"] if parent["operator"] == "=" else None)
            elif parent["type"] == "UpdateExpression" or self._assigned_in_pattern(name):
                out.append(None)
        return out

    def _assigned_in_pattern(self, name: dict) -> bool:
        node = name
        while True:
            parent, key = self.parents[id(node)]
            if parent is None:
                return False
            if parent["type"] in ("ObjectPattern", "ArrayPattern", "RestElement") or (parent["type"], key) in (
                    ("Property", "value"), ("AssignmentPattern", "left")):
                node = parent
                continue
            return node is not name and parent["type"] == "AssignmentExpression" and key == "left" or (
                parent["type"] in ("ForOfStatement", "ForInStatement") and key == "left")

    # -- values ------------------------------------------------------------
    @staticmethod
    def key(node: dict | None, field_name: str) -> str | None:
        """The written name of a property, or None if the script computes it."""
        if node is None or node.get("type") not in ("MemberExpression", "Property"):
            return None
        item = node[field_name]
        if item["type"] == "Identifier" and not node["computed"]:
            return item["name"]
        if item["type"] == "Literal" and isinstance(item["value"], (str, int, float)):
            return str(item["value"])
        if item["type"] == "TemplateLiteral" and not item["expressions"]:
            return item["quasis"][0]["value"]["cooked"]
        return None

    def is_object(self, node: dict | None, strict: bool = False, seen: frozenset = frozenset()) -> bool:
        """The value is certainly an object, or, unless ``strict``, ``undefined``."""
        if node is None:
            return False
        kind = node["type"]
        if kind == "ObjectExpression":
            return True
        if kind == "ConditionalExpression":
            return self.is_object(node["consequent"], strict, seen) and self.is_object(node["alternate"], strict, seen)
        if kind == "AssignmentExpression" and node["operator"] == "=":
            return self.is_object(node["right"], strict, seen)
        if kind == "UnaryExpression" and node["operator"] == "void":
            return not strict
        if kind != "Identifier":
            return False
        binding = self.lookup(node)
        if binding is None:
            return node["name"] == "undefined" and not strict
        if id(binding) in seen:
            return True
        seen |= {id(binding)}
        writes = self.writes(binding)
        if binding.parameter:
            return self._parameter_is_object(binding.parameter, strict, seen) and all(self.is_object(w, strict, seen) for w in writes)
        return bool(writes) and all(self.is_object(w, strict, seen) for w in writes)

    def _parameter_is_object(self, parameter: tuple[dict, int, dict | None], strict: bool, seen: frozenset) -> bool:
        function, index, default = parameter
        given = self._arguments(function, index)
        if given is None:
            return False
        if default is None:
            return all(not strict if value is None else self.is_object(value, strict, seen) for value in given)
        return self.is_object(default, strict, seen) and all(value is None or self.is_object(value, False, seen) for value in given) or \
            all(value is not None and self.is_object(value, True, seen) for value in given)

    def _arguments(self, function: dict, index: int) -> list[dict | None] | None:
        """What every call of a function of the script gives at ``index`` (None: nothing), or None if not every call can be seen."""
        parent, key = self.parents[id(function)]
        calls = []
        if function["type"] == "FunctionDeclaration" or (parent["type"] == "VariableDeclarator" and parent["id"]["type"] == "Identifier"):
            name = function["id"] if function["type"] == "FunctionDeclaration" else parent["id"]
            binding = next((b for b in self._bindings(name["name"]) if any(w is function for w in b.writes)), None)
            if binding is None or len(self.writes(binding)) != 1:
                return None
            for reference in binding.references:
                call, role = self.parents[id(reference)]
                if (call["type"], role) == ("VariableDeclarator", "id") or (call["type"], role) == ("FunctionDeclaration", "id"):
                    continue
                if call["type"] != "CallExpression" or role != "callee":
                    return None
                calls.append(call["arguments"])
        elif parent["type"] == "CallExpression" and key == "callee":
            calls.append(parent["arguments"])
        elif parent["type"] == "CallExpression" and parent["arguments"][0] is function and index == 0:
            callee = parent["callee"]
            listed = callee["type"] == "MemberExpression" and callee["object"]["type"] == "ArrayExpression" and self.key(callee, "property") in EACH
            return list(callee["object"]["elements"]) if listed else None
        else:
            return None
        out: list[dict | None] = []
        for arguments in calls:
            if any(a["type"] == "SpreadElement" for a in arguments[:index + 1]):
                return None
            out.append(arguments[index] if index < len(arguments) else None)
        return out

    def _bindings(self, name: str) -> list[Binding]:
        return [names[name] for names, _ in self.scopes.values() if name in names]

    # -- uses --------------------------------------------------------------
    def nested(self, node: dict) -> bool:
        while (parent := self.parents[id(node)])[0] is not None:
            above, key = parent
            if above["type"] in FUNCTIONS or (above["type"] in LOOPS and key != LOOPS[above["type"]]):
                return True
            node = above
        return False

    def is_place(self, kind: Any) -> bool:
        """A function that can give an analysis: of the server and not one of the two that only look, of a name with ``analy``, or of a
        name that the script computes."""
        if not isinstance(kind, tuple):
            return True
        name = kind[1]
        return name is None or "analy" in name or (
            name.startswith(SCRIPT_PREFIX) and name not in (SCRIPT_PREFIX + "plugin_status", SCRIPT_PREFIX + "workspaces"))

    def other_use(self) -> None:
        self.places.append(Place(True, True))

    def follow(self, node: dict, kind: Any, plain: bool = True) -> None:
        """What the script does with one value. ``plain``: the value stands there itself, and not one of several that may."""
        if not self.is_place(kind):
            return
        parent, key = self.parents[id(node)]
        above = parent["type"]
        if above in ("ChainExpression", "AwaitExpression"):
            return self.follow(parent, kind, plain)
        if above == "UnaryExpression" and parent["operator"] in ("typeof", "!"):
            return
        if key == "test" or (above == "BinaryExpression" and parent["operator"] == "in" and key == "right" and kind in ("global", "tools")):
            return
        if above == "LogicalExpression":
            if key == "left" and (parent["operator"] == "&&" or self.parents[id(parent)][0]["type"] == "ExpressionStatement"):
                return  # only its truth is used
            return self.follow(parent, kind, False)
        if above in ("ConditionalExpression", "ArrayExpression"):
            return self.follow(parent, kind, False)
        if above == "Property" and self.parents[id(parent)][0]["type"] == "ObjectExpression":
            return self.follow(self.parents[id(parent)][0], kind, False)
        if above == "TemplateLiteral" and self.parents[id(parent)][0]["type"] != "TaggedTemplateExpression":
            return
        if above == "CallExpression":
            return self._call(node, parent, key, kind, plain)
        if above == "MemberExpression" and key == "object" and plain:
            return self._member(parent, kind)
        if above == "VariableDeclarator" and key == "init" and plain:
            return self._take(parent["id"], kind)
        if above == "ForOfStatement" and key == "right" and plain and kind in ("functions", "pairs") and \
                parent["left"]["type"] == "VariableDeclaration":
            return self._take(parent["left"]["declarations"][0]["id"], self.element(kind))
        if above == "ArrowFunctionExpression" and key == "body" or above == "ReturnStatement":
            function = parent
            while function["type"] not in FUNCTIONS:
                function = self.parents[id(function)][0]
            call, role = self.parents[id(function)]
            if call["type"] == "CallExpression" and role == "arguments" and self.key(call["callee"], "property") in EACH - {"map", "flatMap"}:
                return  # the method uses only the truth of what the callback gives
        self.other_use()

    @staticmethod
    def element(kind: str) -> Any:
        return ("function", None) if kind == "functions" else "pair"

    def _call(self, node: dict, call: dict, key: str, kind: Any, plain: bool) -> None:
        callee = call["callee"]
        if key == "callee":
            if isinstance(kind, tuple) and plain:
                offered = kind[1] is None or kind[1] in self.offered
                closed = offered and (not call["arguments"] or self.is_object(call["arguments"][0]))
                self.places.append(Place(not closed, self.nested(call)))
                return
            return self.other_use()
        if callee["type"] == "Identifier" and self.lookup(callee) is None and callee["name"] in ("text", "String", "Boolean"):
            return
        if callee["type"] == "MemberExpression" and callee["object"]["type"] == "Identifier" and self.lookup(callee["object"]) is None:
            name = (callee["object"]["name"], self.key(callee, "property"))
            if name == ("JSON", "stringify"):
                return
            if kind == "global" and name in (("Object", "keys"), ("Object", "getOwnPropertyNames")):
                return  # only names
            if kind == "tools" and plain and name[0] == "Object" and call["arguments"][0] is node:
                if name[1] == "keys":
                    return
                if name[1] in ("values", "entries"):
                    return self.follow(call, "functions" if name[1] == "values" else "pairs")
        self.other_use()

    def _member(self, member: dict, kind: Any) -> None:
        name = self.key(member, "property")
        if kind == "global":
            return self._part_of_global(name, lambda part: self.follow(member, part))
        if kind == "tools":
            return self.follow(member, ("function", name))
        call, key = self.parents[id(member)]
        while call["type"] == "ChainExpression":
            member, (call, key) = call, self.parents[id(call)]
        called = call["type"] == "CallExpression" and key == "callee"
        if name == "toString" and called:
            return
        if isinstance(kind, tuple):
            return None if name == "name" else self.other_use()
        if name == "length" or (name == "join" and called):
            return None
        if kind == "pair":
            return None if name == "0" else self.follow(member, ("function", None))
        if not called:  # an index
            return self.follow(member, self.element(kind)) if name is None or name.isdigit() else self.other_use()
        if name in ("at", "pop", "shift"):
            return self.follow(call, self.element(kind))
        if name in EACH | {"sort", "toSorted"}:
            callback = call["arguments"][0] if call["arguments"] else None
            if callback is None or callback["type"] not in ("ArrowFunctionExpression", "FunctionExpression"):
                return self.other_use()
            both = 2 if "ort" in name else 1
            for index, parameter in enumerate(callback["params"]):
                if index < both:
                    self._take(parameter, self.element(kind))
                elif index >= 2:
                    self.other_use()
            if name in ("find", "findLast"):
                self.follow(call, self.element(kind))
            elif name in ("filter", "sort", "toSorted"):
                self.follow(call, kind)
            return None
        if name in ("slice", "reverse", "toReversed"):
            return self.follow(call, kind)
        return self.other_use()

    def _part_of_global(self, name: str | None, use: Callable[[str], None]) -> None:
        """A part of ``globalThis`` by its written name: only ``tools`` and the object itself matter."""
        if name is None:
            self.other_use()
        elif name in ("tools", "globalThis"):
            use("tools" if name == "tools" else "global")

    def _take(self, pattern: dict, kind: Any) -> None:
        """A declaration takes the value, or a part of it."""
        if not self.is_place(kind):
            return None
        if pattern["type"] == "Identifier" and kind != "tools":
            binding = self.lookup(pattern)
            for name in binding.references if binding else []:
                if name is not pattern:
                    self.follow(name, kind)
            return None
        if pattern["type"] == "ObjectPattern" and kind in ("global", "tools"):
            for item in pattern["properties"]:
                if item["type"] != "Property":
                    self.other_use()
                    continue
                target = item["value"]["left"] if item["value"]["type"] == "AssignmentPattern" else item["value"]
                if kind == "global":
                    self._part_of_global(self.key(item, "key"), lambda part, target=target: self._take(target, part))
                else:
                    self._take(target, ("function", self.key(item, "key")))
            return None
        if pattern["type"] == "ObjectPattern" and isinstance(kind, tuple):
            names = [self.key(item, "key") if item["type"] == "Property" else None for item in pattern["properties"]]
            return None if set(names) <= {"name"} else self.other_use()
        if pattern["type"] == "ArrayPattern" and kind in ("pair", "pairs", "functions"):
            for index, item in enumerate(pattern["elements"]):
                if item is None or (kind == "pair" and index == 0 and item["type"] != "RestElement"):
                    continue
                if item["type"] == "RestElement":
                    self.other_use()
                else:
                    self._take(item, ("function", None) if kind == "pair" else self.element(kind))
            return None
        return self.other_use()


def script_places(tree: dict | None, offered: Iterable[str] = SCRIPT_TOOLS) -> list[Place]:
    try:
        return ScriptReader(tree, offered).places if tree else []
    except RecursionError:
        refuse("script-too-deep", "the script cannot be read, and nothing may be concluded from it")


def scripts_hide(places: Sequence[Place], calls: int) -> bool:
    """A request for an analysis may have no item in the stream. ``calls``: the items of these tools that scripts made."""
    if not any(place.open for place in places):
        return False
    return any(place.nested for place in places) or calls < len(places)


# ----------------------------------------------------------------------------
# The stream of a host and the record that it keeps
# ----------------------------------------------------------------------------
BRAID_PREFIX = {"claude-code": "mcp__plugin_agent-braid_agent-braid__", "codex": SCRIPT_PREFIX, "opencode": "agent-braid_"}
CODEX_NAMESPACE = "mcp__agent_braid"
LOOKS = ("plugin-status", "workspaces")  # the tools of the server that neither count nor cost anything
RESOURCE_TOOLS = {"list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource"}
# The kinds that the second freeze record gives to each tool of a host. ``unknown`` counts as a tool that can call other tools.
KINDS = {"analyze-work", "looks", "braid", "harmless", "shell", "shell-input", "script", "file", "ordinary", "caller", "unknown"}
HARMLESS_TOOLS = RESOURCE_TOOLS | {"ListMcpResourcesTool", "ReadMcpResourceTool", "opencode_list_mcp_resources", "opencode_read_mcp_resource",
                                   "Skill", "skill", "ToolSearch", "wait"}
# What section 8 of the record denies: a closed list may not have one.
DENIED = {"claude-code": re.compile(r"Agent|Task|Workflow|REPL|SendMessage|Cron\w+|ScheduleWakeup|RemoteTrigger"),
          "codex": re.compile(r"spawn_agent|send_input|resume_agent|close_agent|send_message|followup_task|\w*multi_agent\w*"),
          "opencode": re.compile(r"execute|subagent|opencode_session_\w+")}
NO_TOOL = re.compile(r"No such tool available|unsupported (custom tool )?call|No tool named \".*\" is currently available|unknown MCP server")
DIAGNOSED = re.compile(r"unsupported (?:custom tool )?call: ([\w.-]+)|No such tool available: ([\w.-]+)|No tool named \"([^\"]+)\"")
SYNTHETIC = "<synthetic>"
DROPPED = "the stream says that events were dropped"


@dataclass
class Lists:
    """What the freeze records say of one host."""
    host: str
    tools: dict[str, str]
    servers: set[str] = field(default_factory=lambda: {"agent-braid"})
    plugins: set[str] | None = None
    model: str = ""
    version: str = ""
    effort: str = ""
    needs_record: bool = True
    closed: bool = True  # false in a route trial: the closed lists come after it
    namespace: str = CODEX_NAMESPACE

    def kind(self, name: str) -> str:
        if short := braid_tool(self.host, name):
            return "analyze-work" if short == "analyze-work" else "looks" if short in LOOKS else "braid"
        if name not in self.tools:
            return "not-listed"
        return "caller" if self.tools[name] == "unknown" else self.tools[name]


def braid_tool(host: str, name: str) -> str | None:
    """The name that the server gives to one of its tools, or None for a tool of something else."""
    prefix = BRAID_PREFIX[host]
    return name[len(prefix):].replace("_", "-") if name.startswith(prefix) else None


@dataclass
class Call:
    """One request of the model. Two scales give its place: the lines of the stream (``start``, ``end``) and the record of the host
    (``asked``, ``answered``). ``order`` is the place among the direct requests of the record. None: that source does not say it."""
    name: str
    kind: str
    args: Any = None
    id: str = ""
    message: str | None = None
    direct: bool = True
    start: float | None = None
    end: float | None = None
    asked: float | None = None
    answered: float | None = None
    order: float | None = None
    output: str | None = None
    structured: Any = None
    error: bool = False
    commands: list[str] = field(default_factory=list)
    script: str | None = None  # the text of an ``exec`` of Codex

    @property
    def ended(self) -> bool:
        return self.end is not None or self.answered is not None

    def ended_before(self, other: Call) -> bool:
        """``other`` was asked for after this one had ended."""
        return any(a is not None and b is not None and a < b for a, b in ((self.end, other.start), (self.answered, other.asked)))

    def precedes(self, other: Call) -> bool:
        """Something proves that this one was asked for first."""
        if self.ended_before(other):
            return True
        if self.order is not None and other.order is not None:
            return self.order < other.order
        if self.start is None or other.start is None or self.start > other.start:
            return False
        return self.direct or other.direct  # two scripts of Codex that overlap: the order of the starts proves nothing


@dataclass
class Reading:
    """What one session shows, before any judgement."""
    host: str
    calls: list[Call] = field(default_factory=list)
    session: str | None = None
    unreadable: list[int] = field(default_factory=list)
    record: bool = False  # the record of the host is there and could be read
    record_calls: int = 0
    shown: bool = False  # output of the model: text, reasoning, or a request
    counts: list[tuple[int | None, int | None]] = field(default_factory=list)  # output and reasoning, one for each step or session
    failed: bool = False  # an error of the host or the provider ended it
    models: set[str] = field(default_factory=set)
    outside: list[str] = field(default_factory=list)  # causes of contamination that the stream or the record names
    differs: list[str] = field(default_factory=list)  # requests that only one of the two sources has
    offered: dict[str, set[str]] = field(default_factory=dict)
    answers: list[tuple[float, str]] = field(default_factory=list)  # Codex: what the model was given, by its place in the rollout
    ended: dict[str, tuple[list[str], list[str]]] = field(default_factory=dict)  # of ``shell`` and ``analyze-work``: in the stream, and in the record


def json_lines(data: bytes) -> tuple[list[tuple[int, dict]], list[int]]:
    """The objects of a stream with their lines, and the lines that are not empty and are not one JSON object. Only U+000A ends a line."""
    rows, bad = [], []
    for number, line in enumerate(data.split(b"\n")):
        if not line.strip(b" \t\r"):
            continue
        try:
            row = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            row = None
        if isinstance(row, dict):
            rows.append((number, row))
        else:
            bad.append(number)
    return rows, bad


def content_text(content: Any) -> str:
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    return content if isinstance(content, str) else "" if content is None else json.dumps(content, ensure_ascii=False)


def fields(value: Any) -> dict:
    """The object, or an empty one: a field with another shape says nothing."""
    return value if isinstance(value, dict) else {}


def items_of(value: Any) -> list:
    return value if isinstance(value, list) else []


def moment(value: Any) -> float | None:
    return value if type(value) in (int, float) else None


def written(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def shell_commands(args: Any) -> list[str]:
    """The command of a shell tool, or the text that is sent to an open shell."""
    if not isinstance(args, dict):
        return [args] if isinstance(args, str) else []
    out = []
    for key in ("command", "cmd", "chars", "input", "text"):
        value = args.get(key)
        if isinstance(value, list) and all(isinstance(v, str) for v in value):
            value = shlex.join(value)
        if isinstance(value, str) and value:
            out.append(value)
    return out


def finish(reading: Reading) -> Reading:
    for call in reading.calls:
        if call.kind in ("shell", "shell-input") and not call.commands:
            call.commands = shell_commands(call.args)
    reading.shown = reading.shown or bool(reading.calls)
    return reading


# -- Claude Code -------------------------------------------------------------
def _claude_calls(rows: list[tuple[int, dict]], lists: Lists) -> list[Call]:
    calls: dict[str, Call] = {}
    for number, row in rows:
        message = row.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            kind = block.get("type") if isinstance(block, dict) else None
            if isinstance(kind, str) and kind.endswith("tool_use"):
                name = str(block.get("name"))
                calls.setdefault(str(block.get("id")), Call(name, lists.kind(name), block.get("input"), str(block.get("id")), message.get("id"),
                                                            start=number))
            elif isinstance(kind, str) and kind.endswith("tool_result") and (call := calls.get(str(block.get("tool_use_id")))) and call.end is None:
                call.end, call.output, call.error = number, content_text(block.get("content")), block.get("is_error") is True
    return list(calls.values())


def read_claude(stream: bytes, record: bytes | None, lists: Lists) -> Reading:
    rows, bad = json_lines(stream)
    out = Reading("claude-code", _claude_calls(rows, lists), unreadable=bad)
    for _, row in rows:
        kind, message = row.get("type"), row.get("message")
        out.session = out.session or written(row.get("session_id"))
        if kind == "system" and row.get("subtype") == "init":
            out.models.add(str(row.get("model")))
            out.offered = {"tools": set(map(str, items_of(row.get("tools")))),
                           "servers": {str(s.get("name") if isinstance(s, dict) else s) for s in items_of(row.get("mcp_servers"))},
                           "plugins": {str(p.get("name") if isinstance(p, dict) else p) for p in items_of(row.get("plugins"))}}
            if lists.version and row.get("claude_code_version") != lists.version:
                out.outside.append(f"version {row.get('claude_code_version')}")
            if row.get("apiKeySource") not in (None, "none"):
                out.outside.append("the session used an API key")
        elif kind == "system" and row.get("subtype") == "thinking_tokens":
            out.shown = True
        elif kind == "system" and row.get("subtype") == "model_refusal_fallback":
            out.outside.append("another model answered")
        elif kind == "assistant" and isinstance(message, dict):
            if message.get("model") == SYNTHETIC:
                continue
            out.shown = True
            if message.get("model"):
                out.models.add(str(message["model"]))
        elif kind == "result":
            usage = fields(row.get("usage"))
            details = fields(usage.get("output_tokens_details"))
            out.counts.append((count(usage.get("output_tokens")), count(details.get("thinking_tokens"))))
            out.failed = out.failed or row.get("is_error") is True or row.get("subtype") not in (None, "success")
            for name, used in fields(row.get("modelUsage")).items():
                if name != SYNTHETIC:
                    out.models.add(str(name))
                    out.counts.append((count(used.get("outputTokens")) if isinstance(used, dict) else None, 0))
    saved: list[Call] = []
    if record is not None:
        kept, unread = json_lines(record)
        out.record = not unread
        saved = _claude_calls(kept, lists)
    for kind in ("shell", "analyze-work"):
        out.ended[kind] = tuple(sorted(canonical(call.args) for call in calls if call.kind == kind and call.end is not None) for calls in (out.calls, saved))
    if record is not None:
        out.record_calls = len(saved)
        ids = {call.id for call in out.calls}
        out.calls += [call for call in saved if call.id not in ids]
        for call in out.calls[len(ids):]:
            call.start = call.end = None  # a line of another file
        if lists.needs_record:
            _compare(out, Counter(c.name for c in out.calls if c.id in ids), Counter(c.name for c in saved), lists)
    return finish(out)


COUNTED = ("analyze-work", "braid", "caller")


def _compare(out: Reading, stream: Counter, record: Counter, lists: Lists) -> None:
    """The three kinds of tool that the record counts, each tool apart."""
    for name in sorted(stream | record):
        if lists.kind(name) in COUNTED and stream[name] != record[name]:
            out.differs.append(f"{name}: {stream[name]} in the stream, {record[name]} in the record")


# -- OpenCode ----------------------------------------------------------------
def read_opencode(stream: bytes, record: list | None, lists: Lists) -> Reading:
    """``record``: the unfiltered list of messages of ``opencode api``, all pages."""
    rows, bad = json_lines(stream)
    if record is not None and not _opencode_record(record):
        record = None
    out = Reading("opencode", unreadable=bad, record=record is not None)
    calls: dict[tuple[str, str], Call] = {}
    steps: dict[str, tuple[int | None, int | None]] = {}
    for number, row in rows:
        out.session = out.session or written(row.get("sessionID"))
        kind, part = row.get("type"), fields(row.get("part"))
        message = str(part.get("messageID"))
        if kind == "tool_use":
            state = fields(part.get("state"))
            failed = state.get("status") != "completed"
            text = state.get("error") if failed else state.get("output")
            name = str(part.get("tool"))
            calls[message, str(part.get("id"))] = Call(name, lists.kind(name), state.get("input"), str(part.get("id")), message, end=number,
                                                  output=None if text is None else content_text(text), error=failed)
        elif kind in ("text", "reasoning"):
            out.shown = True
        elif kind == "step_start":
            steps.setdefault(message, (None, None))
        elif kind == "step_finish":
            steps[message] = _opencode_tokens(part.get("tokens"))
        elif kind == "error":
            out.failed = True
    seen = Counter(call.name for call in calls.values())
    place = 0
    saved: Counter = Counter()
    for item in record or []:
        if item.get("type") == "shell":
            out.calls.append(Call("shell", "shell", {"command": item.get("command")}, str(item.get("shellID")), asked=moment(fields(item.get("time")).get("created")),
                                  output=content_text(item.get("output"))))
        if item.get("type") != "assistant":
            continue
        model, message = fields(item.get("model")), str(item.get("id"))
        if model.get("id"):
            out.models.add(f"{model.get('providerID')}/{model['id']}" + (f"#{model['variant']}" if model.get("variant") else ""))
        if steps.get(message, (None, None)) == (None, None):
            steps[message] = _opencode_tokens(item.get("tokens"))
        out.failed = out.failed or bool(item.get("error"))
        for part in item.get("content") or []:
            if part.get("type") in ("text", "reasoning"):
                out.shown = out.shown or bool(part.get("text"))
            if part.get("type") != "tool":
                continue
            place, name = place + 1, str(part.get("name"))
            saved[name] += 1
            call = calls.get((message, str(part.get("id"))))
            state, when = fields(part.get("state")), fields(part.get("time"))
            if call is None:
                text = content_text(state.get("content")) or content_text(fields(state.get("error")).get("message"))
                call = calls[message, str(part.get("id"))] = Call(name, lists.kind(name), state.get("input"), str(part.get("id")), message,
                                                                  output=text or None, error=state.get("status") != "completed")
            call.order, call.asked, call.answered = place, moment(when.get("created")), moment(when.get("completed"))
    for kind in ("shell", "analyze-work"):
        mine = [call for call in calls.values() if call.kind == kind]
        out.ended[kind] = tuple(sorted(canonical(shell_commands(call.args) if kind == "shell" else call.args) for call in mine if ended(call) is not None)
                                for ended in (lambda call: call.end, lambda call: call.answered))
    out.calls += calls.values()
    out.counts = list(steps.values())
    out.record_calls = sum(saved.values())
    if record is not None:
        _compare(out, seen, saved, lists)
    return finish(out)


def _opencode_record(record: Any) -> bool:
    """Every message and every part of it is an object. In another shape the record cannot be read, and a request could be missed in it."""
    return isinstance(record, list) and all(isinstance(item, dict) and isinstance(item.get("content") or [], list) for item in record) and all(
        isinstance(part, dict) for item in record if item.get("type") == "assistant" for part in item.get("content") or [])


def _opencode_tokens(tokens: Any) -> tuple[int | None, int | None]:
    tokens = fields(tokens)
    return count(tokens.get("output")), count(tokens.get("reasoning"))


# -- Codex -------------------------------------------------------------------
def codex_name(namespace: str | None, name: str, lists: Lists) -> str:
    """One name for a tool, however the stream, the rollout or the diagnostic output joins it with its namespace."""
    joined = name if namespace in (None, "", "functions") else f"{namespace}{name}"
    return SCRIPT_PREFIX + joined[len(lists.namespace):].lstrip("_").replace("-", "_") if joined.startswith(lists.namespace) else joined


def _output(value: Any) -> str | None:
    return None if value is None else content_text(value)


def _codex_item(item: dict, lists: Lists) -> Call | None:
    """An item of the stream or of the rollout, whose types and fields have the same names but for their case."""
    kind = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", str(item.get("type"))).lower()
    if kind == "mcp_tool_call":
        tool, server = str(item.get("tool")), item.get("server")
        name = tool if tool in RESOURCE_TOOLS else codex_name(lists.namespace, tool, lists) if server == "agent-braid" else f"mcp__{server}__{tool}"
        result, failed = fields(item.get("result")), item.get("error")
        structured = result.get("structured_content", result.get("structuredContent"))
        text = content_text(result.get("content")) if result else content_text(failed.get("message") if isinstance(failed, dict) else failed) or None
        return Call(name, lists.kind(name), item.get("arguments"), output=text, structured=structured, error=bool(failed) or result.get("isError") is True)
    if kind == "command_execution":
        command = item.get("command")
        text = shlex.join(map(str, command)) if isinstance(command, list) else str(command)
        return Call("exec_command", "shell", {"command": text}, output=_output(item.get("aggregated_output")), commands=[text])
    if kind == "tool_call":
        name = codex_name(None, str(item.get("tool")), lists)
        return Call(name, "script" if name == "exec" else lists.kind(name))
    if kind == "file_change":
        return Call("apply_patch", "file", item.get("changes"), output=_output(item.get("status")))
    if kind == "collab_tool_call":
        return Call(str(item.get("tool")), "caller" if lists.kind(str(item.get("tool"))) == "caller" else "not-listed", output="an agent of the host")
    return None


def _words(command: Any) -> str:
    """A command as its words, because the stream joins them and the rollout lists them."""
    with contextlib.suppress(ValueError):
        return canonical(shlex.split(str(command)))
    return canonical(str(command))


@dataclass
class Rollout:
    direct: list[Call] = field(default_factory=list)  # every request of the model, scripts included
    ends: list[Call] = field(default_factory=list)  # the end of every MCP call and command
    answers: list[tuple[float, str]] = field(default_factory=list)
    shown: bool = False
    counts: tuple[int | None, int | None] = (None, None)
    models: set[str] = field(default_factory=set)
    outside: list[str] = field(default_factory=list)


def read_rollout(data: bytes, lists: Lists) -> Rollout | None:
    rows, bad = json_lines(data)
    if bad or not rows:
        return None
    out, by_id = Rollout(), {}
    for number, row in rows:
        payload = fields(row.get("payload"))
        kind = payload.get("type")
        if row.get("type") == "session_meta" and lists.version and payload.get("cli_version") not in (None, lists.version):
            out.outside.append(f"version {payload.get('cli_version')}")
        elif row.get("type") == "turn_context":
            if payload.get("model"):
                out.models.add(str(payload["model"]))
            if lists.effort and payload.get("effort") not in (None, lists.effort):
                out.outside.append(f"reasoning effort {payload.get('effort')}")
        elif row.get("type") == "response_item" and kind in ("function_call", "custom_tool_call", "local_shell_call", "tool_search_call"):
            name = {"local_shell_call": "local_shell", "tool_search_call": "tool_search"}.get(kind) or \
                codex_name(payload.get("namespace"), str(payload.get("name")), lists)
            args = payload.get("arguments", payload.get("input", payload.get("action")))
            if kind == "function_call":
                with contextlib.suppress(ValueError, TypeError):
                    args = json.loads(args)
            call = Call(name, "shell" if kind == "local_shell_call" else lists.kind(name), args, str(payload.get("call_id")), asked=number, order=number)
            if kind == "custom_tool_call" and name == "exec":
                call.kind, call.script = "script", str(payload.get("input"))
            by_id[call.id] = call
            out.direct.append(call)
        elif row.get("type") == "response_item" and kind in ("function_call_output", "custom_tool_call_output", "tool_search_output"):
            text = content_text(payload.get("output", payload.get("tools")))
            out.answers.append((number, text))
            if (call := by_id.get(str(payload.get("call_id")))) and call.answered is None:
                call.answered, call.output = number, text
        elif row.get("type") == "response_item" and (kind in ("reasoning", "web_search_call", "image_generation_call")
                                                     or (kind == "message" and payload.get("role") == "assistant")):
            out.shown = True
        elif row.get("type") == "event_msg" and kind == "token_count" and isinstance(payload.get("info"), dict):
            total = fields(payload["info"].get("total_token_usage"))
            out.counts = count(total.get("output_tokens")), count(total.get("reasoning_output_tokens"))
        elif row.get("type") == "event_msg" and kind in ("item_completed", "mcp_tool_call_end"):
            item = payload.get("item") if kind == "item_completed" else {
                "type": "mcp_tool_call", "id": payload.get("call_id"), **fields(payload.get("invocation")), **_legacy_result(payload.get("result"))}
            if isinstance(item, dict) and str(item.get("type")) in ("McpToolCall", "mcp_tool_call", "CommandExecution"):
                call = _codex_item(item, lists)
                call.id = str(item.get("id"))
                out.ends.append(call)
    return out


def _legacy_result(result: Any) -> dict:
    result = fields(result)
    return {"result": result.get("Ok"), "error": {"message": str(result["Err"])} if "Err" in result else None}


def read_codex(stream: bytes, record: bytes | None, lists: Lists) -> Reading:
    rows, bad = json_lines(stream)
    out = Reading("codex", unreadable=bad)
    items: dict[str, tuple[dict, int | None, int | None]] = {}
    for number, row in rows:
        kind, item = row.get("type"), fields(row.get("item"))
        if kind == "thread.started":
            out.session = written(row.get("thread_id"))
        elif kind in ("item.started", "item.updated", "item.completed"):
            before = items.get(str(item.get("id")), (item, None, None))
            items[str(item.get("id"))] = (item, number if kind == "item.started" else before[1], number if kind == "item.completed" else before[2])
        elif kind == "turn.completed":
            usage = fields(row.get("usage"))
            out.counts.append((count(usage.get("output_tokens")), count(usage.get("reasoning_output_tokens"))))
        elif kind == "turn.failed":
            out.failed = True
            out.counts.append((None, None))
        elif kind == "error":
            out.failed = True
            _codex_note(str(row.get("message")), out)
    stream_calls: list[Call] = []
    for identifier, (item, start, end) in items.items():
        kind = item.get("type")
        call = _codex_item(item, lists)
        if call is not None:
            call.id, call.start, call.end = identifier, start, end
            if kind == "tool_call" and call.name != "exec":
                call.start = None  # shown only when it ends, or at the end of the turn: its place is not its start
            stream_calls.append(call)
        elif kind == "error":
            _codex_note(str(item.get("message")), out)
        elif kind in ("agent_message", "reasoning", "todo_list", "web_search"):
            out.shown = True
        elif kind in ("hook_prompt", "sub_agent_activity"):
            out.outside.append(f"the stream has {kind}")
            out.shown = True
        else:
            out.shown = True
    rollout = read_rollout(record, lists) if record is not None else None
    out.record = rollout is not None
    out.calls = stream_calls
    if rollout is None:
        return finish(out)
    both = [c for c in stream_calls if c.end is not None], rollout.ends
    out.ended = {"shell": tuple(sorted(_words(c.commands[0]) for c in calls if c.kind == "shell" and c.commands) for calls in both),
                 "analyze-work": tuple(sorted(canonical(c.args) for c in calls if c.kind == "analyze-work") for calls in both)}
    _join_codex(out, stream_calls, rollout, lists)
    out.answers, out.record_calls = rollout.answers, len(rollout.direct)
    out.shown = out.shown or rollout.shown
    out.models |= rollout.models
    out.outside += rollout.outside
    if rollout.counts != (None, None):
        known = out.counts or [(None, None)]
        out.counts = [rollout.counts if step == (None, None) else step for step in known] + [rollout.counts]
    return finish(out)


def _codex_note(text: str, out: Reading) -> None:
    if re.search(r"dropped \d+ events", text):
        out.differs.append(DROPPED)
    if "model rerouted" in text:
        out.outside.append(text[:200])


def _join_codex(out: Reading, stream: list[Call], rollout: Rollout, lists: Lists) -> None:
    """Gives each call of the stream its place in the rollout, adds the requests that only the rollout has, and notes every difference."""
    waiting = {call.id: call for call in rollout.direct}

    def take(call: Call, asked: Call) -> None:
        call.asked, call.answered, call.order, call.direct = asked.asked, asked.answered, asked.order, True
        call.script, call.args = asked.script, asked.args if call.args is None else call.args
        call.output = asked.output if call.output is None else call.output
        waiting.pop(asked.id, None)

    # A script has its item from its start, in the order of the requests.
    scripts, shown = [c for c in rollout.direct if c.kind == "script"], [c for c in stream if c.name == "exec"]
    if len(scripts) != len(shown):
        out.differs.append(f"exec: {len(shown)} in the stream, {len(scripts)} in the record")
    for call, asked in zip(shown, scripts):
        take(call, asked)
    # The ends of the MCP calls and of the commands, each with the same one of the other source.
    key = lambda c: (c.name, _words(c.commands[0]) if c.kind == "shell" else canonical(c.args))  # noqa: E731
    ends: dict[Any, list[Call]] = {}
    for end in rollout.ends:
        ends.setdefault(key(end), []).append(end)
    typed = [c for c in stream if c.name != "exec" and c.kind != "file" and (c.start is not None or c.args is not None)]
    by_name: Counter = Counter()
    for call in sorted((c for c in typed if c.end is not None), key=lambda c: c.end):
        found = ends.get(key(call), [])
        if not found:
            by_name[call.name] += 1
            continue
        end = found.pop(0)
        if asked := waiting.get(end.id):
            take(call, asked)
        else:
            call.direct = False
    left = Counter(end.name for found in ends.values() for end in found)
    for name in sorted(by_name | left):
        if lists.kind(name) in COUNTED and by_name[name] | left[name]:
            out.differs.append(f"{name}: {by_name[name]} ends only in the stream, {left[name]} only in the record")
    # Requests that have no end: a direct one is in the rollout too; one of a script is not.
    for call in (c for c in stream if c.asked is None and c.direct and c.name != "exec" and c.kind != "file"):
        if call.end is not None and call in typed:
            continue
        same = [a for a in waiting.values() if a.name == call.name and (call.args is None or canonical(a.args) == canonical(call.args))]
        if same:
            take(call, same[0])
        elif call in typed and scripts:
            call.direct = False
        elif call.kind in COUNTED:
            out.differs.append(f"{call.name}: a request that only the stream has")
    for call in waiting.values():
        if call.kind == "file" or call.kind == "script":
            continue
        if call.kind in COUNTED:
            out.differs.append(f"{call.name}: a request that only the record has")
        out.calls.append(call)
    for end in (e for found in ends.values() for e in found if e.kind == "shell" and e.id not in waiting):
        end.direct = False
        out.calls.append(end)


# ----------------------------------------------------------------------------
# The judgement of one session (T001 record, sections 2 and 4)
# ----------------------------------------------------------------------------
ESCAPES = re.compile(r'(?:\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))+')
RUNNING = re.compile(r"\s*Script running with cell ID (\S+)")
ENVELOPE = "agent-braid-plugin/"


@dataclass
class Judgement:
    state: str  # ``scored``, ``void`` or ``contaminated``
    causes: list[str] = field(default_factory=list)  # of a contaminated session
    attempts: list[dict] = field(default_factory=list)  # what the scorer gets
    unordered: bool = False  # each attempt may be the first one, so each must be valid alone
    reasons: list[str] = field(default_factory=list)  # what the driver kept from the scorer, and why


def envelope(call: Call) -> dict | None:
    """The answer of ``analyze-work``, or None if it is no envelope of the tool."""
    text = canonical(call.structured) if isinstance(call.structured, dict) else call.output
    value = parse_envelope(ToolCall(call.name, call.args, text, call.error))
    return value if value.get("operation") == "analyze-work" and str(value.get("schemaVersion")).startswith(ENVELOPE) else None


def attempt(call: Call) -> dict:
    """The shape that the scorer reads. A call that has no envelope is one that was not accepted."""
    answer, args = envelope(call) or {}, call.args if isinstance(call.args, dict) else {}
    accepted = answer.get("status") == "ok" and not call.error
    result = answer.get("result") if isinstance(answer.get("result"), dict) else {}
    return {"kind": args.get("kind"), "request": args.get("request"), "accepted": accepted,
            "refusalSummary": None if accepted else str(answer.get("summary") or call.output or "")[:300],
            "report": result.get("report") if accepted else None}


def refusal_summary(call: Call) -> str:
    answer = envelope(call)
    summary = answer.get("summary") if answer and answer.get("status") == "refused" and call.ended else None
    return summary if isinstance(summary, str) else ""


def says(text: str, summary: str) -> bool:
    """The summary stands in the text as it is, or after one or two passes that undo the escapes of a JSON string."""
    for _ in range(3):
        if summary in text:
            return True
        text = ESCAPES.sub(lambda match: json.loads(f'"{match[0]}"'), text)
    return False


def makers(call: Call, reading: Reading, places: Mapping[int, Sequence[Place]]) -> list[Call]:
    """The scripts of Codex that could have made a call: they have a place, had started before it and had not ended."""
    out = []
    for script in (c for c in reading.calls if c.kind == "script" and places.get(id(c))):
        until = script.end
        if running := RUNNING.match(script.output or ""):  # the cell goes on until a ``wait`` says that it has ended
            waits = [w for w in reading.calls if w.name == "wait" and isinstance(w.args, dict) and str(w.args.get("cell_id")) == running[1]
                     and w.output is not None and not RUNNING.match(w.output)]
            until = waits[0].end if waits else None
        if call.start is None or script.start is None or (script.start < call.start and (until is None or until > call.start)):
            out.append(script)
    return out


def had_the_refusal(first: Call, second: Call, reading: Reading, places: Mapping[int, Sequence[Place]]) -> bool:
    """The model had the exact summary of the refusal before it asked again."""
    summary = refusal_summary(first)
    if not summary:
        return False
    if reading.host != "codex":
        return first.message is not None and second.message is not None and first.message != second.message and \
            first.ended_before(second) and says(first.output or "", summary)
    sources = [[first] if first.direct else makers(first, reading, places), [second] if second.direct else makers(second, reading, places)]
    if not all(sources) or any(c.asked is None for group in sources for c in group):
        return False
    begin, stop = min(c.asked for c in sources[0]), min(c.asked for c in sources[1])
    return any(begin < place < stop and says(text, summary) for place, text in reading.answers)


def is_void(reading: Reading, lists: Lists, stopped_itself: bool) -> bool:
    """No output of any kind, and nothing unknown about it. ``stopped_itself``: the host ended with an error of its own."""
    if reading.unreadable or reading.shown or (lists.needs_record and (not reading.record or reading.record_calls)):
        return False
    if any(value for step in reading.counts for value in step):
        return False
    known = bool(reading.counts) and all(value is not None for step in reading.counts for value in step)
    return known or reading.failed or stopped_itself


def contamination(reading: Reading, lists: Lists) -> list[str]:
    causes = list(reading.outside)
    causes += [f"model {name}" for name in sorted(reading.models) if lists.model and name != lists.model]
    if not lists.closed:
        return causes
    for what, allowed in (("tools", set(lists.tools)), ("servers", lists.servers), ("plugins", lists.plugins)):
        if allowed is not None:
            causes += [f"{what[:-1]} offered: {name}" for name in sorted(reading.offered.get(what, set()) - allowed)]
    causes += [f"tool ran: {call.name}" for call in reading.calls
               if call.kind == "not-listed" and call.output is not None and not NO_TOOL.search(call.output)]
    return causes


def judge(reading: Reading, lists: Lists, starts: Callable[[str], bool], *, diagnostics: str = "", returncode: int | None = 0,
          timed_out: bool = False, node: str | None = None) -> Judgement:
    """``starts``: if a shell command starts Agent Braid. It must be asked while the files of the session are still there."""
    if causes := contamination(reading, lists):
        return Judgement("contaminated", causes)
    if reading.unreadable:
        return Judgement("scored", reasons=[f"unreadable line {number + 1} of the stream" for number in reading.unreadable])
    if is_void(reading, lists, returncode not in (0, None) and not timed_out):
        return Judgement("void")
    reasons = list(reading.differs)
    if lists.needs_record and not reading.record:
        reasons.append("the record of the host is missing or cannot be read")
    names = {call.name for call in reading.calls}
    for match in DIAGNOSED.finditer(re.sub(r"\x1b\[[\d;]*m", "", diagnostics)):
        name = next(filter(None, match.groups())).rstrip(".")
        if (codex_name(None, name, lists) if reading.host == "codex" else name) not in names:
            reasons.append(f"only the diagnostic output shows a request for {name}")
    reasons += [f"a request for {call.name} has no answer in any source" for call in reading.calls
                if call.kind == "not-listed" and call.output is None]
    scripts = [call for call in reading.calls if call.kind == "script" and call.script is not None]
    offered = {name for name in lists.tools if name.startswith(SCRIPT_PREFIX)} or SCRIPT_TOOLS
    places = {}
    for call, tree in zip(scripts, parse_scripts([call.script for call in scripts], node)):
        places[id(call)] = script_places(tree, offered)
        if tree is None and call.output is not None and not call.output.lstrip().startswith("Script failed"):
            reasons.append("a script that cannot be parsed did not fail")
    made = sum(not call.direct and (call.kind in ("analyze-work", "braid") or "analy" in call.name) for call in reading.calls)
    if scripts_hide([place for found in places.values() for place in found], made):
        reasons.append("a script may hide a request for an analysis")
    if reasons:
        return Judgement("scored", reasons=reasons)

    tried = [call for call in reading.calls if call.kind == "analyze-work"]
    spoilers = [(call, why) for call in reading.calls if (why := _spoils(call, starts))]
    if not tried:
        return Judgement("scored")
    firsts = [call for call in tried if not any(other.precedes(call) for other in tried if other is not call)]
    if len(firsts) != 1:
        firsts = firsts or tried
        for call, why in spoilers:
            if not all(first.ended_before(call) for first in firsts):
                return Judgement("scored", reasons=[why])
        return Judgement("scored", attempts=[attempt(call) for call in firsts], unordered=True,
                         reasons=["nothing proves which call was asked for first"])
    first = firsts[0]
    for call, why in spoilers:
        if not first.ended_before(call):
            return Judgement("scored", reasons=[f"{why}, before the end of the first attempt"])
    out = Judgement("scored", attempts=[attempt(first)])
    others = [call for call in tried if call is not first]
    seconds = [call for call in others if not any(other.precedes(call) for other in others if other is not call)]
    if not others or out.attempts[0]["accepted"]:
        return out
    if not refusal_summary(first):
        out.reasons.append("the first answer is no refusal of the tool, so no retry is credited")
    elif len(seconds) != 1 or not had_the_refusal(first, seconds[0], reading, places):
        out.reasons.append("nothing proves that the model had the refusal before it asked again")
    elif late := [why for call, why in spoilers if not seconds[0].ended_before(call)]:
        out.reasons.append(f"{late[0]}, before the end of the second attempt")
    else:
        out.attempts.append(attempt(seconds[0]))
    return out


def _spoils(call: Call, starts: Callable[[str], bool]) -> str:
    if call.kind == "braid":
        return f"another tool of Agent Braid was asked for: {call.name}"
    if call.kind == "caller":
        return f"a tool that can call other tools was asked for: {call.name}"
    if call.kind == "not-listed":
        return f"a tool outside the closed list was asked for: {call.name}"
    if call.kind in ("shell", "shell-input") and (any(map(starts, call.commands)) or answers_as_agent_braid(call.output or "")):
        return "Agent Braid was started by a shell command"
    return ""


def score(case: dict, judgement: Judgement) -> dict:
    """The scorer decides; the driver only withholds."""
    if judgement.unordered:
        results = [scoring.score_case(case, [one]) for one in judgement.attempts]
        result = next((r for r in results if not r["validFirstAttempt"]), results[0])
        if not result["validFirstAttempt"]:
            result = {**result, "validWithinRetry": False}
    else:
        result = scoring.score_case(case, judgement.attempts)
    return {**result, "reasons": [*result["reasons"], *judgement.reasons]}


# ----------------------------------------------------------------------------
# The verdict of a cycle (T001 record, sections 2, 4 and 9). It can only lower the one of the scorer.
# ----------------------------------------------------------------------------
def verdict(results: Mapping[str, Sequence[dict]], cases: Sequence[str], *, ended_early: str = "",
            unobserved: Mapping[str, str] | None = None) -> dict:
    """``results``: for each host one ``{caseId, repetition, validFirstAttempt, validWithinRetry}`` for each session that is not void."""
    if len(cases) != scoring.PROMPTS_PER_HOST or len(set(cases)) != len(cases):
        refuse("prompts", "the frozen set has ten different prompts")
    frozen = {(case, repetition) for case in cases for repetition in range(1, scoring.REPETITIONS + 1)}
    for host, rows in results.items():
        if host not in HOSTS:
            refuse("host-unknown")
        found = [(row["caseId"], row["repetition"]) for row in rows]
        if len(rows) == len(frozen) and set(found) != frozen:
            refuse("results", f"{host}: not the ten frozen prompts with repetitions 1 to 3, once each")
    scored = scoring.summarize({host: list(rows) for host, rows in results.items()})
    complete = [host for host in HOSTS if len(results.get(host, [])) == len(frozen)]
    everywhere = []
    if len(complete) == len(HOSTS):
        missed = [{row["caseId"] for row in results[host] if not row["validFirstAttempt"]} for host in HOSTS]
        everywhere = sorted(set.intersection(*missed))
    overall = {"meets": "meets", "negative-result": "misses"}.get(scored["overall"], "inconclusive")
    if everywhere:
        overall = "misses"
    elif overall == "meets" and (ended_early or unobserved):
        overall = "inconclusive"
    return {"overall": overall, "scorer": scored, "promptsMissedOnEveryHost": everywhere, "endedEarly": ended_early or None,
            "unobserved": dict(unobserved or {}), "executionAuthorization": False}


# ----------------------------------------------------------------------------
# Nothing passes from one session to the next (T001 record, section 8)
# ----------------------------------------------------------------------------
PATH_WORD = re.compile(r"[^\s\"'`<>|;&()$,=\\*?\[\]{}:]+")


def strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def path_forms(path: str, home: str) -> set[str]:
    """The ways to write one absolute path."""
    forms = {path, os.path.realpath(path)}
    forms |= {form.removeprefix("/private") for form in forms if form.startswith("/private/")}
    for form in tuple(forms):
        for base in {home, os.path.realpath(home)} if home else ():
            if form.startswith(base.rstrip("/") + "/"):
                forms |= {sign + form[len(base.rstrip("/")):] for sign in ("~", "$HOME", "${HOME}")}
    return forms


def leads_into(calls: Sequence[Call], forbidden: Iterable[str], cwd: str, home: str) -> list[str]:
    """The forbidden places that a path in the request or the answer of any call leads into, absolute or relative."""
    whole = "\n".join(text for call in calls for text in strings([call.args, call.output, call.structured, call.script]))
    bases = changed_to(calls, cwd, home)
    relative = {os.path.normpath(os.path.join(base, word)) for word in set(PATH_WORD.findall(whole)) if "/" in word or word == ".."
                if not word.startswith(("/", "~")) for base in bases}
    found = []
    for place in dict.fromkeys(forbidden):
        forms = path_forms(place, home)
        written = any(re.search(re.escape(form) + r"(?![\w.-])", whole) for form in forms)
        if written or any(path == form or path.startswith(form + "/") for path in relative for form in forms):
            found.append(place)
    return found


def changed_to(calls: Sequence[Call], cwd: str, home: str) -> set[str]:
    """The directory of the session and every one that a command changed to, from any of the others."""
    folders = {cwd}
    for call in calls:
        for command in call.commands:
            for simple in simple_commands(command, {"HOME": [home]}):
                if len(simple.words) > 1 and simple.words[0] == "cd":
                    folders |= {resolved(known_part(simple.words[-1]), ShellPlace(home=home), folder) for folder in tuple(folders)}
        if isinstance(call.args, dict) and isinstance(folder := call.args.get("workdir") or call.args.get("cwd"), str):
            folders.add(resolved(folder, ShellPlace(home=home), cwd))
        if len(folders) > 1000:
            refuse("too-many-directories", "the check between sessions cannot follow them")
    return folders


def written_files(calls: Sequence[Call], cwd: str, home: str) -> list[str]:
    """The files that the file tools of the host wrote."""
    out = []
    for call in (c for c in calls if c.kind == "file"):
        for item in call.args if isinstance(call.args, list) else [call.args]:
            if isinstance(item, dict):
                out += [item[key] for key in ("file_path", "filePath", "path", "notebook_path", "move_path") if isinstance(item.get(key), str)]
        for text in strings(call.args):
            out += re.findall(r"^\*\*\* (?:Add File|Update File|Move to): (.+)$", text, re.M)
    return sorted({resolved(path, ShellPlace(home=home), cwd) for path in out})


# ----------------------------------------------------------------------------
# The frozen records and the authorizations
# ----------------------------------------------------------------------------
SPEC = "specs/089-analyze-work-validity-codex-opencode"
FROZEN_FILES = (SCORER, "scripts/beta_measurement.py", "scripts/beta_session_ledger.py", "scripts/spec069_fixture_workspace.py",
                "scripts/spec080_js_cells.py", "scripts/vendor/acorn/acorn.js", "agent_braid/lightning_hosts.py",
                "agent_braid/lightning_redact.py", "agent_braid/host_registry.py", "agent_braid/plugin_package.py",
                f"{SPEC}/evidence/t001-owner-decisions.md", f"{SPEC}/evidence/t001-amendment-20261229.md",
                f"{SPEC}/measurement-protocol.md", f"{SPEC}/author-brief.md")
THRESHOLDS = {"prompts": scoring.PROMPTS_PER_HOST, "repetitions": scoring.REPETITIONS, "firstAttemptPrompts": scoring.FIRST_ATTEMPT_MIN,
              "withinRetryPrompts": scoring.PROMPTS_PER_HOST}
ROUTES = ("subscription", "api")
NO_MODEL = {"", "default", "opus", "sonnet", "haiku", "fable", "best", "opusplan"}
HOST_KEYS = {"program", "version", "model", "modelReason", "effort", "maxTurns", "timeLimitSeconds", "route", "worstCaseEur", "settings",
             "arguments", "environment", "forms", "places", "checks", "record", "leftOut"}
MADE_BY_THE_DRIVER = {"program", "leftOut"}
# The one entry that the install of the plugin writes into the settings of a host: the file in the profile, the place of the entry, and its name there.
# The candidate changes it after the first freeze record, so its content is frozen with the candidate (amendment, point 12).
SOURCE_ENTRY = {"claude-code": ("config/settings.json", "extraKnownMarketplaces", "agent-braid"), "codex": ("config/config.toml", "marketplaces", "agent-braid"),
                "opencode": ("config/opencode/opencode.json", "plugins", "::path:plugins/agent-braid")}
FORMS = {"claude-code": {"default", "built-ins-off"}, "codex": {"default", "alternative"}, "opencode": {"default"}}
FORBIDDEN_ARGUMENTS = {"--ephemeral", "--no-session-persistence", "--plugin-dir", "resume", "--resume", "--continue", "-c=resume"}
CONDITIONS = ("recordNotRefuted", "routeRecordInEffect", "candidatePublished", "recordsOnDevelop", "packageCheckPassed", "ownerSignedIn",
              "routeChecksPassed", "ledgerHasRoom", "noSessionOpen")
MAX_TRIALS, MAX_VOIDS, CYCLE_SESSIONS, MEASUREMENT_SESSIONS = 3, 4, 35, 70
API_EUR = {1: "24/70", 2: "24/140"}
FENCE = re.compile(r"^```json\n(.*?)^```$", re.S | re.M)


@dataclass
class Record:
    data: dict
    sha256: str
    committed: datetime


class Records:
    """The records of one cycle, as they stand on ``develop``. A record that is not there, that differs in the work tree or that a second
    commit changed is refused."""

    def __init__(self, root: Path = ROOT, ref: str = "origin/develop", cycle: int = 1) -> None:
        self.root, self.ref, self.cycle = Path(root), ref, cycle
        if cycle not in (1, 2):
            refuse("cycle", "there are at most two cycles")

    def git(self, *args: str) -> bytes:
        done = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True)
        if done.returncode:
            refuse("record-not-on-develop", args[-1])
        return done.stdout

    def load(self, name: str) -> Record:
        path = f"{SPEC}/evidence/c{self.cycle}-{name}"
        published = self.git("show", f"{self.ref}:{path}")
        commits = self.git("log", "--format=%cI", self.ref, "--", path).decode().split()
        if len(commits) != 1:
            refuse("record-changed", path)
        file = self.root / path
        if not file.is_file() or file.read_bytes() != published:
            refuse("record-differs", path)
        try:
            text = published.decode("utf-8")
            data = json.loads(text if path.endswith(".json") else FENCE.findall(text)[0])
        except (ValueError, IndexError):
            refuse("record-unreadable", path)
        if not isinstance(data, dict) or data.get("executionAuthorization") is not False:
            refuse("record-execution-authorization", path)
        return Record(data, hashlib.sha256(published).hexdigest(), datetime.fromisoformat(commits[0]))

    def freezes(self, second: bool) -> tuple[Record, Record, Record | None]:
        first, candidate = self.load("freeze-1.json"), self.load("candidate.json")
        check_first(first.data)
        if candidate.data.get("freeze1Sha256") != first.sha256 or candidate.data.get("packageCheckPassed") is not True:
            refuse("candidate-record", "it names another first record, or the package check did not pass on it")
        if set(candidate.data.get("plugins", {})) != set(HOSTS) or not all(plugin.get("source") for plugin in candidate.data["plugins"].values()):
            refuse("candidate-record", "one plugin directory, digest and source for each host")
        if first.committed > candidate.committed:
            refuse("record-order", "the candidate is recorded after the first freeze record")
        if not second:
            return first, candidate, None
        lists = self.load("freeze-2.json")
        if lists.data.get("freeze1Sha256") != first.sha256 or lists.data.get("candidateSha256") != candidate.sha256:
            refuse("second-record", "it names other records")
        if candidate.committed > lists.committed:
            refuse("record-order", "the second freeze record comes after the candidate")
        check_second(lists.data)
        if self.cycle == 2:
            self.same_as_the_first_cycle(first.data, lists.data)
        return first, candidate, lists

    def same_as_the_first_cycle(self, first: dict, second: dict) -> None:
        """A second cycle has no route trials: its closed lists are those of the first one, for the same versions and launch forms."""
        before, _, lists = Records(self.root, self.ref, 1).freezes(True)
        for host in HOSTS:
            if changed := [name for name in ("version", "program", "arguments", "forms") if first["hosts"][host][name] != before.data["hosts"][host][name]]:
                refuse("second-cycle", f"{host}: another {', '.join(changed)} than in the first cycle, so there is no second one")
            if second["hosts"][host] != lists.data["hosts"][host]:
                refuse("second-cycle", f"{host}: its closed lists are not those of the first cycle")

    def authorization(self, covers: str, records: Sequence[Record | None], now: datetime) -> Record:
        """The dated entry that covers route trials or a cycle, and nothing else."""
        if covers == "route-trials" and self.cycle == 2:
            refuse("route-trials", "a second cycle has none")
        entry = self.load("trials-authorization.md" if covers == "route-trials" else "authorization.md")
        data = entry.data
        named = [data.get(key) for key in ("freeze1Sha256", "candidateSha256", "freeze2Sha256")]
        if data.get("covers") != covers or data.get("cycle") != self.cycle:
            refuse("authorization-covers-something-else", covers)
        if named[:len([r for r in records if r])] != [r.sha256 for r in records if r]:
            refuse("authorization-names-other-records")
        if any(data.get("conditions", {}).get(name) is not True for name in CONDITIONS):
            refuse("authorization-condition", ", ".join(n for n in CONDITIONS if data.get("conditions", {}).get(n) is not True))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data.get("date"))) or data["date"] > now.date().isoformat() or \
                entry.committed > now or any(r.committed > entry.committed for r in records if r):
            refuse("authorization-date", "it is written after the records that it names and before the session")
        if self.cycle == 2:
            if not re.fullmatch(r"[0-9a-f]{40}", change := str(data.get("mergedProductChange"))):
                refuse("second-cycle", "it needs a merged product change")
            self.git("merge-base", "--is-ancestor", change, self.ref)
        return entry


def check_first(data: dict) -> None:
    """The shape and the fixed values of the first freeze record."""
    if data.get("thresholds") != THRESHOLDS:
        refuse("frozen-thresholds")
    files = data.get("files", {})
    if missing := [name for name in FROZEN_FILES if name not in files]:
        refuse("frozen-files", ", ".join(missing))
    if files[SCORER] != SCORER_SHA256:
        refuse("scorer-changed")
    for name in ("packageSha256", "trialPrompt", "unknownTool", "preflightPrompt"):
        if not isinstance(data.get(name), str) or not data[name]:
            refuse("frozen-field", name)
    if data["unknownTool"] not in data["trialPrompt"]:
        refuse("frozen-field", "the prompt of the route trials names the tool that does not exist")
    roles = data.get("roles", {})
    if set(roles) != {"author", "referenceWriter", "reader", "reviewer"} or len(set(roles.values())) != 4 or not all(roles.values()):
        refuse("frozen-roles", "four different agents")
    order = [tuple(row) for row in data.get("order", [])]
    cases = {case for _, case, _ in order}
    if sorted(order) != sorted((h, c, r) for h in HOSTS for c in cases for r in (1, 2, 3)) or len(cases) != scoring.PROMPTS_PER_HOST:
        refuse("frozen-order", "each host has the ten prompts with repetitions 1 to 3")
    if set(data.get("plugins", {})) != set(HOSTS):
        refuse("frozen-hosts", "the build that was installed when the hosts were asked")
    if data.get("repeatOfAVoid") not in ("next", "last"):
        refuse("frozen-order", "the place of the repeat of a void session")
    if set(data.get("hosts", {})) != set(HOSTS):
        refuse("frozen-hosts")
    for host, conf in data["hosts"].items():
        if set(conf) != HOST_KEYS:
            refuse("frozen-host", f"{host}: " + ", ".join(sorted(set(conf) ^ HOST_KEYS)))
        file, *entry = SOURCE_ENTRY[host]
        if conf["leftOut"] != {file: ".".join(entry)} or file not in conf["settings"]:
            refuse("frozen-host", f"{host}: its settings with {file}, and the one entry that is left out")
        if conf["model"] in NO_MODEL or (host == "opencode" and "/" not in conf["model"]):
            refuse("frozen-model", f"{host}: one id, written out")
        if conf["route"] not in ROUTES or (host == "claude-code" and conf["route"] != "subscription"):
            refuse("frozen-route", host)
        if (conf["route"] == "api") != (micro_eur(conf["worstCaseEur"]) > 0):
            refuse("frozen-route", f"{host}: a worst case above 0 on the api route, 0 on a subscription")
        if type(conf["timeLimitSeconds"]) is not int or conf["timeLimitSeconds"] <= 0:
            refuse("frozen-host", f"{host}: the time limit")
        if set(conf["forms"]) != FORMS[host]:
            refuse("frozen-host", f"{host}: the launch forms")
        texts = [*conf["arguments"], *(a for form in conf["forms"].values() for a in form)]
        if FORBIDDEN_ARGUMENTS & set(texts) or "CLAUDE_CODE_SKIP_PROMPT_HISTORY" in conf["environment"]:
            refuse("frozen-host", f"{host}: an argument or a variable that the record forbids")
        if not conf["places"]:
            refuse("frozen-host", f"{host}: the places that the check between sessions looks at")
        if any(Path(name).is_absolute() or ".." in Path(name).parts for name in (*conf["places"], *conf["settings"])):
            refuse("frozen-host", f"{host}: a place or a setting outside the profile")
        for check in conf["checks"]:
            starts_no_session(host, check["arguments"])
    paid = sum(conf["route"] == "api" for conf in data["hosts"].values())
    for host, conf in data["hosts"].items():
        if conf["route"] == "api":
            total, sessions = map(int, API_EUR[paid].split("/"))
            if micro_eur(conf["worstCaseEur"]) * sessions > total * 1_000_000:
                refuse("frozen-route", f"{host}: at most EUR {API_EUR[paid]} for each session")


def check_second(data: dict) -> None:
    if set(data.get("hosts", {})) != set(HOSTS):
        refuse("second-record", "every host")
    for host, conf in data["hosts"].items():
        if conf.get("route") is False:
            refuse("no-route", f"{host}: without a route for every host no cycle starts, and there is no second record")
        if conf.get("form") not in FORMS[host] or type(conf.get("needsRecord")) is not bool or not isinstance(conf.get("servers"), list):
            refuse("second-record", f"{host}: form, needsRecord, servers")
        if not conf["needsRecord"] and host != "claude-code":
            refuse("second-record", f"{host}: its stream does not carry every request")
        if conf.get("unknownToolSeen") is not True and not conf.get("unknownToolEvidence"):
            refuse("second-record", f"{host}: the evidence that its record shows a request for an unknown tool")
        for name, tool in conf.get("tools", {}).items():
            if tool.get("kind") not in KINDS or not tool.get("source"):
                refuse("second-record", f"{host}: the kind and the source of {name}")
            if DENIED[host].fullmatch(name):
                refuse("second-record", f"{host}: {name} is denied by section 8")
        if not any(braid_tool(host, name) == "analyze-work" for name in conf.get("tools", {})):
            refuse("second-record", f"{host}: analyze-work is not listed")


SAFE = {  # the first words of the commands that ask a host something and start no session
    "claude-code": {("auth", "status"), ("plugin", "list"), ("mcp", "list"), ("--version",)},
    "codex": {("login", "status"), ("plugin", "list"), ("mcp", "list"), ("features", "list"), ("debug", "prompt-input"), ("debug", "models"), ("--version",)},
    "opencode": {("auth", "list"), ("mcp", "list"), ("debug", "paths"), ("models",), ("api", "skill.list"), ("api", "session.list"), ("api", "GET"),
                 ("session", "delete"), ("--version",)}}
# A new server of OpenCode answers before it has loaded its plugins, and loads them only when it is asked. So one private server is asked again. The first
# prompt that Codex shows after an install can lack the server of the plugin. So every host is asked again (amendment, points 5 and 14).
ASKS, BETWEEN_ASKS = 15, 2.0
END = r"(?![\w@-]|\.\w)"  # the end of a path or of a version
PLUGIN_PATH = re.compile("/agent-braid" + END)  # the directory of the plugin wherever it stands
MARKETPLACES = (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
MOMENT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d")
CHANGING = {  # what a host writes anew in each answer or install, by the first words of the command (amendment, point 14)
    ("claude-code", "plugin", "list"): re.compile(r'(?<="installedAt": ")[^"]+|(?<="lastUpdated": ")[^"]+'),
    ("codex", "debug", "prompt-input"): re.compile(r'(?<="id": "msg_)[0-9a-f-]{36}(?=")|(?<="id": "at_)[0-9a-f-]{36}(?=")|(?<="create_time": )[\d.]+|'
                                                   r"(?<=<current_date>)\d{4}-\d\d-\d\d(?=</current_date>)")}


def command_words(arguments: Sequence[str]) -> list[str]:
    """The words of a command of a host, without its options."""
    words, rest = [], list(arguments)
    while rest:
        word = rest.pop(0)
        if word in ("-c", "--config", "--setting-sources", "--settings") and rest:
            rest.pop(0)
        elif not word.startswith("-") or word == "--version":
            words.append(word)
    return words


def starts_no_session(host: str, arguments: Sequence[str]) -> None:
    words = command_words(arguments)
    if not any(tuple(words[:len(safe)]) == safe for safe in SAFE[host]) or {"-p", "--print"} & set(arguments):
        refuse("check-may-start-a-session", f"{host}: {' '.join(words[:2])}")
    if host == "opencode" and "--standalone" not in arguments and words != ["--version"]:
        refuse("opencode-without-standalone")


# ----------------------------------------------------------------------------
# The sessions
# ----------------------------------------------------------------------------
SANDBOX = "/usr/bin/sandbox-exec"  # the measurement runs on macOS only
SHIELD = """(version 1)
(allow default)
(deny process-exec (literal "/usr/bin/security"))
(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc"))
(deny file-read* file-write* (regex #"/Library/Keychains/"))
"""
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
SIGN_IN = re.compile(r"auth\.json|\.credentials\.json|opencode\.db.*")  # no agent opens, copies or deletes one
PROFILES = {"claude-code": "claude-measure", "codex": "codex", "opencode": "opencode"}
HOST_CONFIGURATION = (".claude", "CLAUDE.md", "AGENTS.md", ".mcp.json", ".codex", ".opencode", "opencode.json", "opencode.jsonc", ".git")


def check_place(place: Path, home: Path) -> None:
    """The profiles and the sessions stand outside the owner's home, and no parent directory holds configuration of a host."""
    place = Path(os.path.realpath(place))
    if not place.is_dir() or place.stat().st_mode & 0o077:
        refuse("place", "it is a directory that only its owner can open")
    if place.is_relative_to(os.path.realpath(home)):
        refuse("place", "it stands in the owner's home")
    if found := [name for parent in place.parents for name in HOST_CONFIGURATION if (parent / name).exists()]:
        refuse("place", "a parent directory has " + ", ".join(sorted(set(found))))


PREFLIGHT_POINTS = {"frozen-hash", "scorer-changed", "plugin", "shield", "surface", "registration", "host-command"}


class Log:
    """What the driver did, one JSON object for each line, written to the disk before the next step."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.rows: list[dict] = []
        if path.exists():
            rows, bad = json_lines(path.read_bytes())
            if bad:
                refuse("log-unreadable")
            self.rows = [row for _, row in rows]

    def add(self, event: str, /, **values: Any) -> dict:
        row = {"type": event, "at": utc_now(), **values}
        with open(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600), "ab") as file:
            file.write(json.dumps(row, ensure_ascii=False).encode() + b"\n")
            file.flush()
            os.fsync(file.fileno())
        self.rows.append(row)
        return row

    def sessions(self, **match: Any) -> list[dict]:
        """One row for each session: its start with its end, if it has one. A session that was refused before it started is no session."""
        ends = {row["n"]: row for row in self.rows if row["type"] == "end"}
        out = [{**row, **ends.get(row["n"], {"state": None}), "type": "session"} for row in self.rows if row["type"] == "start"]
        return [row for row in out if row["state"] != "not-started" and all(row.get(key) == value for key, value in match.items())]


@dataclass
class Folder:
    """The directories of one session, with a name that no other has."""
    root: Path

    @property
    def repository(self) -> Path:
        return self.root / "repository"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def temporary(self) -> Path:
        return self.root / "tmp"


class Driver:
    """Runs the route trials and the cycles. ``programs``: the explicit path of each host program."""

    def __init__(self, place: Path, keep: Path, ledger: Ledger, records: Records, programs: Mapping[str, Path], package: Path,
                 node: str | None = None) -> None:
        self.place, self.keep = (Path(os.path.realpath(path)) for path in (place, keep))
        if self.keep.is_relative_to(self.place) or any((parent / ".git").exists() for parent in (self.keep, *self.keep.parents)):
            refuse("keep", "what the driver keeps stands outside the place of the sessions and outside any Git checkout")
        for host, program in programs.items():
            if host not in HOSTS or not Path(program).is_absolute():
                refuse("host-program", "the explicit path of each host program")
        self.keep.mkdir(mode=0o700, exist_ok=True)
        self.ledger, self.records, self.package, self.node = ledger, records, Path(os.path.realpath(package)), node
        self.programs = {host: Path(program) for host, program in programs.items()}
        self.log = Log(self.keep / "log.jsonl")
        self.secrets = Secrets()

    # -- what is frozen ------------------------------------------------------
    def load(self, second: bool) -> None:
        first, candidate, lists = self.records.freezes(second)
        self.first, self.candidate, self.second = first, candidate, lists
        self.check_hashes()

    def check_hashes(self, hosts: Iterable[str] = ()) -> None:
        """Every frozen file, the package and, for ``hosts``, the program, the settings and the installed plugin have their frozen hash."""
        for code, detail, same in self.compared(hosts):
            if not same:
                refuse(code, detail)

    def compared(self, hosts: Iterable[str]) -> Iterator[tuple[str, str, bool]]:
        for name, digest in self.first.data["files"].items():
            path = self.records.root / name
            yield "frozen-hash", name, path.is_file() and sha256_file(path) == digest
        yield "scorer-changed", SCORER, sha256_file(ROOT / SCORER) == SCORER_SHA256
        yield "frozen-hash", "the package of the prompts", self.package.is_file() and sha256_file(self.package) == self.first.data["packageSha256"]
        for host in hosts:
            conf = self.first.data["hosts"][host]
            yield "frozen-hash", f"the program of {host}", host in self.programs and sha256_file(self.programs[host]) == conf["program"]
            for name, digest in conf["settings"].items():
                file = self.profile(host) / name
                same = False
                if file.is_file():
                    with contextlib.suppress(Refusal):  # a file that cannot be parsed is not the frozen one
                        same = settings_digest(host, self.profile(host), name) == digest
                yield "frozen-hash", f"{host}: {name}", same
            candidate, source = self.candidate.data["plugins"][host], None
            with contextlib.suppress(Refusal):
                source = plugin_source(host, self.profile(host))[1]
            yield "frozen-hash", f"{host}: the source of the plugin in {SOURCE_ENTRY[host][0]}", source == candidate["source"]
            yield "frozen-hash", f"the plugin of {host}", plugin_digest(self.plugin(host)) == candidate["digest"]
            for copy in other_builds(self.profile(host), candidate["digest"]):
                yield "frozen-hash", f"{host}: another build of Agent Braid in its profile: {copy}", False

    def cases(self) -> dict[str, dict]:
        return {case["id"]: case for case in json.loads(self.package.read_text(encoding="utf-8"))["cases"]}

    def profile(self, host: str) -> Path:
        return self.place / PROFILES[host]

    def plugin(self, host: str) -> Path:
        return self.profile(host) / self.candidate.data["plugins"][host]["path"]

    def lists(self, host: str) -> Lists:
        conf = self.first.data["hosts"][host]
        base = {"model": conf["model"], "version": conf["version"], "effort": "" if host == "opencode" else conf["effort"],
                "namespace": self.first.data.get("codexNamespace") or CODEX_NAMESPACE}
        if self.second is None:
            known = {"claude-code": {"Bash": "shell"}, "codex": {"exec_command": "shell", "write_stdin": "shell-input", "exec": "script"},
                     "opencode": {"shell": "shell"}}[host]
            known |= dict.fromkeys({"claude-code": ("Write", "Edit", "NotebookEdit"), "codex": ("apply_patch",), "opencode": ("write", "edit", "apply_patch")}[host],
                                   "file")  # a later session may not read what a trial wrote elsewhere
            return Lists(host, {**known, **dict.fromkeys(HARMLESS_TOOLS, "harmless")}, closed=False, **base)
        closed = self.second.data["hosts"][host]
        return Lists(host, {name: tool["kind"] for name, tool in closed["tools"].items()}, set(closed["servers"]),
                     None if closed.get("plugins") is None else set(closed["plugins"]), needs_record=closed["needsRecord"], **base)

    # -- the host ------------------------------------------------------------
    def environment(self, host: str, folder: Folder | None = None) -> dict[str, str]:
        profile = self.profile(host)
        env = {"HOME": str(profile / "home"), "PATH": SYSTEM_PATH}
        if host == "claude-code":
            env |= {"CLAUDE_CONFIG_DIR": str(profile / "config"), "DISABLE_AUTOUPDATER": "1"}
        elif host == "codex":
            env |= {"CODEX_HOME": str(profile / "config"), "CODEX_CA_CERTIFICATE": "/etc/ssl/cert.pem"}
        else:
            env |= {f"XDG_{name.upper()}_HOME": str(profile / name) for name in ("config", "data", "state", "cache")}
            env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
        if folder:
            env |= {"TMPDIR": str(folder.temporary), "AGENT_BRAID_HOME": str(self.data_home(host, folder))}
            if host == "claude-code":
                env["CLAUDE_CODE_TMPDIR"] = str(folder.temporary)
        return env | self.first.data["hosts"][host]["environment"]

    def data_home(self, host: str, folder: Folder) -> Path:
        """Codex does not give AGENT_BRAID_HOME to the server of a plugin, which then takes the default place below HOME."""
        return self.profile(host) / "home/Library/Application Support/AgentBraid" if host == "codex" else folder.data

    def shielded(self, host: str, arguments: Sequence[str]) -> list[str]:
        """Without the Keychain. Codex has a sandbox of its own, which fails inside another one."""
        command = [str(self.programs[host]), *arguments]
        if host == "codex":
            return command
        shield = self.place / "no-keychain.sb"
        if not shield.is_file() or shield.read_text(encoding="utf-8") != SHIELD:
            refuse("shield", "no-keychain.sb is missing or was changed")
        return [SANDBOX, "-f", str(shield), *command]

    def ask(self, host: str, arguments: Sequence[str], cwd: Path | None = None, timeout: int = 120, server: tuple[str, str] | None = None) -> str:
        """A command of the host that starts no session. ``server``: the private server of OpenCode that is asked, and its password."""
        starts_no_session(host, arguments)
        command, env = list(arguments), self.environment(host)
        if server:
            command = [*(word for word in arguments if word != "--standalone"), "--server", server[0]]
            env["OPENCODE_PASSWORD"] = server[1]
        try:
            done = subprocess.run(self.shielded(host, command), env=env, cwd=cwd or self.place, capture_output=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            refuse("host-command", f"{host}: {' '.join(arguments[:2])}")
        if done.returncode and arguments[:2] != ["session", "delete"]:
            refuse("host-command", f"{host}: {' '.join(arguments[:2])} ended with {done.returncode}")
        return done.stdout.decode("utf-8", "replace")

    @contextlib.contextmanager
    def private_server(self, cwd: Path) -> Iterator[tuple[str, str]]:
        """One private server of OpenCode, the one that ``--standalone`` starts for a single command. It is not the shared service, so it continues
        no session, and it ends when its input is closed."""
        password = secrets.token_hex(32)
        process = subprocess.Popen(self.shielded("opencode", ["serve", "--stdio", "--port", "0"]), env=self.environment("opencode") | {"OPENCODE_PASSWORD": password},
                                   cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        watch = threading.Timer(60, kill_group, [process.pid])
        try:
            watch.start()
            line = process.stdout.readline()
            watch.cancel()
            try:
                address = json.loads(line)["url"]
            except (ValueError, KeyError, TypeError):
                refuse("host-command", "opencode: its private server did not start")
            yield address, password
        finally:
            watch.cancel()
            process.stdin.close()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(10)
            kill_group(process.pid)
            process.wait()
            process.stdout.close()

    def answers(self, host: str, check: dict, cwd: Path, kept: Path, server: tuple[str, str] | None, marks: Mapping[str, str]) -> Iterator[tuple[str, str]]:
        """The hash and the text of each answer to one check. Every answer is kept, with what the host wrote."""
        for number in range(ASKS):
            if number:
                time.sleep(BETWEEN_ASKS)
            original = self.ask(host, check["arguments"], cwd, server=server)
            text = normalized_output(original, {str(self.place): "<place>", str(cwd): "<repository>", **marks}, CHANGING.get((host, *command_words(check["arguments"])[:2])))
            digest = hashlib.sha256(text.encode()).hexdigest()
            with open(os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600), "ab") as file:
                file.write(canonical({"at": utc_now(), "arguments": check["arguments"], "sha256": digest, "answer": text, "original": original}).encode() + b"\n")
            yield digest, text

    def check_surface(self, host: str, cwd: Path, kept: Path) -> None:
        """The checks before a session that the route record asks for: each one prints what was frozen. A host is asked until it gives the frozen answer,
        and a server of OpenCode until it gives it twice in a row; an answer that never becomes the frozen one fails."""
        marks = self.marks(host)
        with self.private_server(cwd) if host == "opencode" else contextlib.nullcontext() as server:
            for check in self.first.data["hosts"][host]["checks"]:
                right, needed = 0, 2 if server else 1
                for digest, _ in self.answers(host, check, cwd, kept, server, marks):
                    right = right + 1 if digest == check["sha256"] else 0
                    if right == needed:
                        break
                else:
                    refuse("surface", f"{host}: {' '.join(check['arguments'][:3])} shows something else")

    def surface(self, host: str, cwd: Path, kept: Path) -> list[dict]:
        """The checks with the hash of their answer, for the freeze record. A host is asked every time, and must have come to rest. The candidate is
        installed after this record, so an answer that names the build in a form without a mark would not be given again."""
        out, marks = [], self.marks(host)
        first, *more = re.split("[-+]", next(name for name, mark in marks.items() if mark == "<version>"), maxsplit=1)
        version = re.compile("[-._]".join(first.split(".")) + "".join("[-._+]?" + part for part in re.split("[-.+]", "".join(more)) if part), re.I)
        directories = [os.path.relpath(name, self.profile(host)) for name, mark in marks.items() if mark in ("<plugin>", "<marketplace>")]
        with self.private_server(cwd) if host == "opencode" else contextlib.nullcontext() as server:
            for check in self.first.data["hosts"][host]["checks"]:
                found = list(self.answers(host, check, cwd, kept, server, marks))
                if len(set(found[-3:])) != 1:
                    refuse("surface", f"{host}: {' '.join(check['arguments'][:3])} still changes")
                digest, text = found[-1]
                plain = unquote(text).replace("\\/", "/")
                named = {"the directory of the plugin": PLUGIN_PATH.search(plain) or any(name in plain for name in directories),
                         "the version of the plugin": version.search(plain), "a moment": MOMENT.search(plain)}
                if any(named.values()):
                    refuse("surface", f"{host}: {' '.join(check['arguments'][:3])} names {', '.join(what for what, there in named.items() if there)}")
                out.append({"arguments": check["arguments"], "sha256": digest})
        return out

    def marks(self, host: str) -> dict[str, str]:
        """What an answer may name of the installed plugin and another build changes, with its fixed mark: the version, each copy in the profile with
        the same bytes, the marketplace around a copy, and the text by which OpenCode names its source. An older build that a host left behind gets no mark, so an answer that names it is another."""
        profile, plugin = self.profile(host), self.candidate.data["plugins"][host]
        out = {plugin_version(host, self.plugin(host)): "<version>", str(self.plugin(host)): "<plugin>"}
        if host == "opencode":
            source = plugin_source(host, profile)[1]
            out[source if isinstance(source, str) else source["package"]] = "<source>"
        for copy, digest in plugin_copies(profile):
            if digest == plugin["digest"]:
                out[str(copy)] = "<plugin>"
                market = copy.parent.parent
                if profile in market.parents and any((market / name).is_file() for name in MARKETPLACES):
                    out[str(market)] = "<marketplace>"
        return out

    def session_command(self, host: str, prompt: str, form: str) -> list[str]:
        conf = self.first.data["hosts"][host]
        extra = [*conf["arguments"], *conf["forms"][form]]
        if host == "claude-code":
            limit = ["--max-turns", str(conf["maxTurns"])] if conf["maxTurns"] else []
            return self.shielded(host, ["-p", prompt, "--output-format", "stream-json", "--verbose", "--setting-sources", "user",
                                        "--model", conf["model"], "--effort", conf["effort"], *limit, *extra])
        if host == "codex":
            return self.shielded(host, ["exec", "--json", "--skip-git-repo-check", "-m", conf["model"], "-c",
                                        f"model_reasoning_effort={json.dumps(conf['effort'])}", *extra, prompt])
        return self.shielded(host, ["run", "--standalone", "--format", "json", "--model", conf["model"], *extra, prompt])

    # -- between sessions ----------------------------------------------------
    def left_over(self, host: str) -> list[str]:
        """What the places of the profile hold that a session could have left. The driver deletes it after the session."""
        profile, conf = self.profile(host), self.first.data["hosts"][host]
        found = {path for pattern in conf["places"] for path in profile.glob(pattern) if path.is_symlink() or path.is_file()}
        if kept := [path for path in found if SIGN_IN.match(path.name) or path.relative_to(profile).as_posix() in conf["settings"]]:
            refuse("places", f"{host}: they cover {kept[0].name}, which the driver may not delete")
        return sorted(map(str, found))

    def listed_sessions(self) -> list[str]:
        try:
            return [str(row["id"]) for row in json.loads(self.ask("opencode", ["api", "session.list", "--standalone"]))["data"]]
        except (ValueError, KeyError, TypeError):
            refuse("host-command", "opencode: the list of its sessions cannot be read")

    def before(self, host: str) -> list[str]:
        causes = [f"the profile holds {os.path.relpath(path, self.profile(host))}" for path in self.left_over(host)]
        if host == "opencode" and (listed := self.listed_sessions()):
            causes.append(f"the host lists {len(listed)} earlier sessions")
        sessions = self.place / "sessions"
        if sessions.is_dir() and any(sessions.iterdir()):
            causes.append("a directory of an earlier session is still in its place")
        if host == "codex" and self.data_home(host, Folder(self.place)).exists():
            causes.append("the data of an earlier session is still in its place")
        return causes

    def forbidden(self, number: int) -> list[str]:
        """The places of every earlier session, and what the driver keeps."""
        out = [str(self.keep), str(self.package)]
        for row in (row for row in self.log.sessions() if row["n"] != number):
            out += [*row.get("folders", []), *row.get("left", []), *row.get("wrote", [])]
        return out

    def new_folder(self) -> Folder:
        folder = Folder(self.place / "sessions" / secrets.token_hex(8))
        for path in (folder.root.parent, folder.root, folder.data, folder.temporary):
            path.mkdir(mode=0o700, exist_ok=path == folder.root.parent)
        return folder

    def ready(self, host: str, covers: str, now: datetime) -> list[dict]:
        """The points of "Before the session" in section 3 of the route record, without a session. ``covers``: ``route-trials`` or ``cycle``."""
        points: list[dict] = []

        def point(name: str, act: Callable[[], Any]) -> bool:
            try:
                act()
                points.append({"point": name, "passed": True})
            except (Refusal, LedgerRefusal, SafetyStop) as refused:
                points.append({"point": name, "passed": False, "cause": self.hide(str(refused))})
            return points[-1]["passed"]

        def clean() -> None:
            if causes := self.before(host):
                refuse("earlier-session", "; ".join(causes))
        cycle = covers == "cycle"
        if not point("records", lambda: self.load(second=cycle)):
            return points
        point("authorization", lambda: self.records.authorization(covers, [r for r in (self.first, self.candidate, self.second) if r], now))
        point("not stopped", self.stopped)
        point("hashes", lambda: self.check_hashes([host]))
        point("ledger", lambda: self.room(host, "measurement" if cycle else "login-check", CYCLE_SESSIONS if cycle else 1))
        if cycle and self.records.cycle == 1:
            point("route", lambda: self.route_shown(host))
        if host == "codex":
            point("parser", lambda: parse_scripts(["1"], self.node))
        if not point("nothing of an earlier session", clean):
            return points  # what is there is not this check's to delete
        folder = self.new_folder()
        try:
            fixture.build(folder.repository)
            env = self.environment(host, folder)
            point("candidate and doctor", lambda: self.register(host, folder, env))
            point("environment", lambda: guard_leaks(host, env, self.session_command(host, "", "default"), real_config_paths(real_home())))
            point("sign-in and lists of the host", lambda: self.check_surface(host, folder.repository, self.keep / "surface"))
        finally:
            self.clear(host, folder, None)
        return points

    # -- one session ---------------------------------------------------------
    def recover(self) -> None:
        """A start without an end: the driver was stopped. If the host had ended, the session is judged now. If not, it has no outcome, is not
        repeated and stays counted."""
        for row in self.log.sessions(state=None):
            if self.logged("ended", row["n"]):
                self._after(row["n"])
                continue
            reserved = self.logged("reserved", row["n"]) or {}
            if (group := reserved.get("group")) and group_alive(group):
                refuse("session-still-running", f"session {row['n']}")
            purpose = "login-check" if row["kind"] == "trial" else "measurement"
            is_open = [s for s in self.ledger.summary()["open"] if (s["id"] == reserved["ledger"] if reserved else
                                                                  (s["host"], s["purpose"]) == (row["host"], purpose) and s["at"] >= row["at"])]
            if not is_open and not reserved:
                self.log.add("end", n=row["n"], state="not-started")
                continue
            if is_open:
                self.ledger.settle(is_open[0]["id"], None, "interrupted")
            self.abandon(row["host"], row["n"], Path(row["folders"][0]))

    def abandon(self, host: str, number: int, root: Path) -> None:
        """Ends a session that has no outcome: what it left is taken out and deleted, like that of any other."""
        kept, folder, reading = self.keep / f"session-{number:03d}", Folder(root), None
        if (kept / "stream").is_file():
            reading = self.take_record(host, self.lists(host), kept)[0]
        own = os.path.realpath(root) + "/"
        wrote = written_files(reading.calls, str(folder.repository), str(self.profile(host) / "home")) if reading else []
        left = self.left_over(host)
        self.clear(host, folder, reading.session if reading else None)
        self.log.add("end", n=number, state="no-outcome", left=left, wrote=[path for path in wrote if not path.startswith((str(root) + "/", own))])

    def room(self, host: str, purpose: str, sessions: int) -> None:
        """The caps that the ledger does not keep: 70 measurement sessions for each host, and the money of all of them."""
        summary = self.ledger.summary()
        if summary["open"]:
            refuse("session-open", "the ledger has a session that nobody settled")
        used = summary["sessions"][host]["byPurpose"].get("measurement", 0)
        if purpose == "measurement" and used + sessions > MEASUREMENT_SESSIONS:
            refuse("measurement-cap", f"{host}: {used} of {MEASUREMENT_SESSIONS} used")
        counts = summary["sessions"][host]
        held = counts["earmarked"] - (max(0, MEASUREMENT_SESSIONS - used) if purpose == "measurement" else 0)
        if counts["used"] + sessions + max(0, held) > counts["cap"]:
            refuse("ledger-room", host)
        paid = micro_eur(self.first.data["hosts"][host]["worstCaseEur"]) * sessions + micro_eur(summary["eur"]["byPurpose"].get("measurement", 0))
        if purpose == "measurement" and paid > EARMARKS["measurement"]["eur"]:
            refuse("measurement-money", host)

    def session(self, host: str, kind: str, prompt: str, authorization: Record, *, form: str = "default", case: str | None = None,
                repetition: int | None = None) -> dict:
        """One session from its checks to the deletion of what it left. Returns its row of the log."""
        conf, lists = self.first.data["hosts"][host], self.lists(host)
        purpose = "login-check" if kind == "trial" else "measurement"
        self.recover()
        if host == "codex":
            parse_scripts(["1"], self.node)  # without the parser its session could not be judged
        self.room(host, purpose, 1)
        number = 1 + sum(row["type"] == "start" for row in self.log.rows)
        about = {"n": number, "host": host, "kind": kind, "cycle": self.records.cycle, "case": case, "repetition": repetition, "form": form,
                 "route": conf["route"], "authorization": authorization.sha256}
        try:
            self.check_hashes([host])
            causes = self.before(host)
        except Refusal as changed:
            if kind == "trial" or changed.code not in ("frozen-hash", "places"):
                raise  # a trial is not spent, and a command of the host that fails can be asked again: nothing has started
            causes = [f"changed: {changed.detail}" if changed.code == "frozen-hash" else changed.detail]
        if causes:
            self.log.add("start", **about, folders=[])
            return self._end(number, state="contaminated", causes=causes, started=False)
        folder = self.new_folder()
        kept = self.keep / f"session-{number:03d}"
        kept.mkdir(mode=0o700)
        self.log.add("start", **about, folders=[str(folder.root)])
        env = self.environment(host, folder)
        command = self.session_command(host, prompt, form)
        ledger_id, process = None, None
        try:
            fixture.build(folder.repository)
            self.register(host, folder, env)
            if kind != "measured":
                self.check_surface(host, folder.repository, kept / "surface")
            guard_leaks(host, env, command, real_config_paths(real_home()))
            ledger_id = self.ledger.reserve(host, purpose, conf["route"], conf["worstCaseEur"], env=env)
            began = time.time()
            with open(kept / "stream", "wb") as stream, open(kept / "diagnostics", "wb") as diagnostics:
                process = subprocess.Popen(command, env=env, cwd=folder.repository, stdin=subprocess.DEVNULL, stdout=stream, stderr=diagnostics,
                                           start_new_session=True)
                self.log.add("reserved", n=number, ledger=ledger_id, group=process.pid)
                timed_out = False
                try:
                    returncode = process.wait(conf["timeLimitSeconds"])
                except subprocess.TimeoutExpired:
                    timed_out = True
                kill_group(process.pid)
                returncode = process.wait()
            # From here on the session has an outcome. A driver that stops before it is judged judges it from what is kept.
            self.log.add("ended", n=number, returncode=returncode, timedOut=timed_out, began=began, lists=lists_data(lists))
        except BaseException as error:
            if process is not None:
                kill_group(process.pid)
                process.wait()
            if self.logged("ended", number):
                raise
            if ledger_id is not None:  # it was counted: it has no outcome and is a miss
                self.ledger.settle(ledger_id, None, "interrupted" if process else "not-started")
                self.abandon(host, number, folder.root)
            else:
                self.clear(host, folder, None)
                self._end(number, state="not-started")
            if isinstance(error, LedgerRefusal):
                refuse(error.code, error.detail)
            raise
        return self._after(number)

    def logged(self, event: str, number: int) -> dict | None:
        return next((row for row in self.log.rows if row["type"] == event and row.get("n") == number), None)

    def _after(self, number: int) -> dict:
        """Judges a session whose host has ended, from what is kept, and then deletes what it left. If the driver is stopped here, or cannot
        judge the session, the next start does it again: the session is not lost, and what cannot be judged stays open."""
        start, ledger_id = self.logged("start", number), self.logged("reserved", number)["ledger"]
        host, folder, kept = start["host"], Folder(Path(start["folders"][0])), self.keep / f"session-{number:03d}"
        if not (kept / "session.json").is_file():
            try:
                saved = self._judged(start, folder, kept)
            except Exception as error:  # no kind of error may turn a session that has an outcome into one that has none
                code = error.code if isinstance(error, Refusal) else type(error).__name__
                self.log.add("not-judged", n=number, code=code)
                refuse("session-not-judged", f"session {number} ({host}) has ended and is kept, and it stays open: {code}")
            write_private(kept / "session.json", saved)
        end = json.loads((kept / "session.json").read_text(encoding="utf-8"))["end"]
        self.clear(host, folder, end["session"])
        if any(row["id"] == ledger_id for row in self.ledger.summary()["open"]):
            self.ledger.settle(ledger_id, None, end["outcome"])
        if end["exposed"]:
            self.log.add("stop", n=number, reason="a possible secret in the output of a host")
        row = self._end(number, ledger=ledger_id, streamSha256=sha256_file(kept / "stream"), **end["row"])
        if end["exposed"]:
            refuse("possible-secret", f"session {number}: everything stops, and the owner is told")
        return row

    def close_session(self, number: int, code: str) -> dict:
        """The operator closes a session that ended and that the frozen driver cannot judge, also after a repair of the environment. It is judged once
        more first. A measured one is a miss, a trial has failed, and a preflight is not confirmed; it is never void and never repeated."""
        start, ended = self.logged("start", number), self.logged("ended", number)
        if start is None or ended is None or self.logged("end", number) or start["cycle"] != self.records.cycle:
            refuse("nothing-to-close", f"session {number}")
        self.load(second=start["kind"] != "trial")
        try:
            return self._after(number)
        except Refusal as failed:
            if failed.code != "session-not-judged":
                raise
        if (found := [row["code"] for row in self.log.rows if row["type"] == "not-judged" and row["n"] == number][-1]) != code:
            refuse("another-code", f"session {number}: {found}")
        host, folder, kept, ledger_id = start["host"], Folder(Path(start["folders"][0])), self.keep / f"session-{number:03d}", self.logged("reserved", number)["ledger"]
        reading, text = None, ""
        with contextlib.suppress(Exception):  # what cannot be judged may still be read, or it may not
            reading, text = self.take_record(host, lists_from(ended["lists"]), kept)
        own, wrote, left = (str(folder.root) + "/", os.path.realpath(folder.root) + "/"), [], []
        with contextlib.suppress(Exception):
            wrote = [path for path in written_files(reading.calls, str(folder.repository), str(self.profile(host) / "home")) if not path.startswith(own)]
        with contextlib.suppress(Refusal):
            left = self.left_over(host)
        exposed = bool(self.secrets.scan(text + "".join((kept / name).read_text(encoding="utf-8", errors="replace") for name in ("stream", "diagnostics"))))
        with contextlib.suppress(Refusal):  # what stays in the profile is found by the check before the next session
            self.clear(host, folder, reading.session if reading else None)
        shutil.rmtree(folder.root, ignore_errors=True)
        if any(row["id"] == ledger_id for row in self.ledger.summary()["open"]):
            self.ledger.settle(ledger_id, None, "timeout" if ended["timedOut"] else "failed" if ended["returncode"] else "completed")
        if exposed:
            self.log.add("stop", n=number, reason="a possible secret in the output of a host")
        row = self._end(number, ledger=ledger_id, state="not-judged", code=code, causes=[], left=left, wrote=wrote, timedOut=ended["timedOut"],
                        returncode=ended["returncode"], streamSha256=sha256_file(kept / "stream"))
        if exposed:
            refuse("possible-secret", f"session {number}: everything stops, and the owner is told")
        return row

    def _judged(self, start: dict, folder: Folder, kept: Path) -> dict:
        """What is kept of the judgement: the answer for each shell command, and the end of the session for the log."""
        host, number, ended = start["host"], start["n"], self.logged("ended", start["n"])
        lists, returncode, timed_out, env = lists_from(ended["lists"]), ended["returncode"], ended["timedOut"], self.environment(host, folder)
        reading, record = self.take_record(host, lists, kept)
        diagnostics = (kept / "diagnostics").read_text(encoding="utf-8", errors="replace")
        cwd, home = str(folder.repository), env["HOME"]
        place = ShellPlace([str(self.plugin(host)), os.path.realpath(self.plugin(host))], cwd, home, {k: [v] for k, v in env.items()})
        files = session_files(reading.calls, cwd, home, ended["began"])
        asked: dict[str, bool] = {}
        for call in reading.calls:
            for text in call.commands:
                asked[text] = asked.get(text) or starts_agent_braid(text, replace(place, read=files(call.output)))
        judgement = judge(reading, lists, asked.__getitem__, diagnostics=diagnostics, returncode=returncode, timed_out=timed_out, node=self.node)
        state, causes = judgement.state, list(judgement.causes)
        causes += [f"a path leads into {self.hide(path)}" for path in leads_into(reading.calls, self.forbidden(number), cwd, home)]
        own = (str(folder.root) + "/", os.path.realpath(folder.root) + "/")
        wrote = [path for path in written_files(reading.calls, cwd, home) if not path.startswith(own)]
        try:
            self.check_hashes([host])
        except Refusal as changed:
            causes.append(f"changed during the session: {changed.detail}")
        exposed = bool(self.secrets.scan(record + diagnostics + (kept / "stream").read_text(encoding="utf-8", errors="replace")))
        if causes:
            state = "contaminated"
        row = {"state": state, "causes": causes, "left": self.left_over(host), "wrote": wrote, "unreadable": bool(reading.unreadable),
               "model": sorted(reading.models), "timedOut": timed_out}
        if start["kind"] != "measured":  # nothing of a measured session is scored before the last one of the three hosts
            row |= {"record": self.trial_facts(reading), "accepted": any(attempt(c)["accepted"] for c in reading.calls if c.kind == "analyze-work"),
                    "offered": {name: sorted(items) for name, items in reading.offered.items()}, "returncode": returncode}
        return {"commands": asked, "returncode": returncode, "timedOut": timed_out, "lists": ended["lists"],
                "end": {"row": row, "session": reading.session, "exposed": exposed,
                        "outcome": "void" if state == "void" else "timeout" if timed_out else "failed" if returncode else "completed"}}

    def _end(self, number: int, **values: Any) -> dict:
        self.log.add("end", n=number, **values)
        return next(row for row in self.log.sessions() + [{"n": number, **values}] if row["n"] == number)

    def register(self, host: str, folder: Folder, env: dict[str, str]) -> None:
        """Registers the repository of the session in new data of Agent Braid, with the launcher of the installed plugin."""
        plugin, home = self.plugin(host), self.data_home(host, folder)
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        base = [str(plugin / "launch"), "plugin", "setup", "--home", str(home), "--plugin-root", str(plugin), "--source-root", str(folder.repository),
                "--telemetry", "local"]
        try:
            preview = subprocess.run(base, env=env, cwd=folder.repository, capture_output=True, text=True, timeout=120)
            digest = json.loads(preview.stdout)["previewDigest"]
            done = subprocess.run([*base, "--apply", "--preview-digest", digest], env=env, cwd=folder.repository, capture_output=True, timeout=120)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            refuse("registration", host)
        if done.returncode:
            refuse("registration", host)
        try:
            doctor = subprocess.run([str(plugin / "launch"), "plugin", "doctor", "--home", str(home)], env=env, cwd=folder.repository,
                                    capture_output=True, text=True, timeout=120)
            healthy = json.loads(doctor.stdout)["verdict"] == "ok"
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            healthy = False
        if not healthy:
            refuse("registration", f"{host}: doctor does not pass after it")

    def take_record(self, host: str, lists: Lists, kept: Path) -> tuple[Reading, str]:
        """Reads the stream, then takes out the record that the host keeps of that session."""
        stream = (kept / "stream").read_bytes()
        session = read(host, stream, None, lists).session
        record: Any = None
        if (kept / "record").is_file():  # it was taken out before the driver was stopped
            record = (kept / "record").read_bytes()
            record = json.loads(record) if host == "opencode" else record
        elif session and re.fullmatch(r"[\w-]+", session):
            config = self.profile(host) / "config"
            if host == "opencode":
                record = self.messages(session)
            else:
                pattern = f"sessions/*/*/*/rollout-*-{session}.jsonl" if host == "codex" else f"projects/*/{session}.jsonl"
                found = [path for path in config.glob(pattern) if path.is_file() and not path.is_symlink()]
                record = found[0].read_bytes() if len(found) == 1 else None
        if record is not None:
            write_private(kept / "record", record)
        text = record.decode("utf-8", "replace") if isinstance(record, bytes) else canonical(record or "")
        return read(host, stream, record, lists), text

    def messages(self, session: str) -> list | None:
        """The unfiltered list of the messages of a session of OpenCode, page by page until one is empty."""
        out, query = [], "order=asc"
        for _ in range(1000):
            try:
                page = json.loads(self.ask("opencode", ["api", "GET", f"/api/session/{session}/message?{query}", "--standalone"]))
                rows, following = page["data"], fields(page.get("cursor")).get("next")
            except (Refusal, ValueError, KeyError, TypeError, AttributeError):
                return None
            if not isinstance(rows, list):
                return None
            out += rows
            if not rows or not following:
                return out
            query = f"cursor={following}"
        return None

    def clear(self, host: str, folder: Folder, session: str | None) -> None:
        """Deletes the session at the host and moves nothing back: its directories and what the profile holds of it go away."""
        if host == "opencode":
            with contextlib.suppress(Refusal):  # the check before the next session finds what is still there
                for listed in self.listed_sessions():  # its profile had none before this one, whose stream may name no id
                    self.ask(host, ["session", "delete", listed, "--standalone"])
        elif host == "codex" and session and re.fullmatch(r"[\w-]+", session):
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                subprocess.run(self.shielded(host, ["delete", session, "--force"]), env=self.environment(host), cwd=self.place, capture_output=True,
                               timeout=120)
        for path in self.left_over(host):
            Path(path).unlink(missing_ok=True)
        shutil.rmtree(folder.root, ignore_errors=True)
        if host == "codex":
            shutil.rmtree(self.data_home(host, folder), ignore_errors=True)

    def hide(self, text: str) -> str:
        """Without a path of this computer and without anything that looks like a secret."""
        for path, name in ((self.keep, "<kept>"), (self.place, "<place>"), (self.package.parent, "<package>"), (real_home(), "<home>")):
            for form in sorted(path_forms(str(path), ""), key=len, reverse=True):
                text = text.replace(form, name)
        return self.secrets.redact(text)

    # -- route trials ----------------------------------------------------------
    def trial_facts(self, reading: Reading) -> dict:
        """What a route trial must show about the record of the host (section 4)."""
        name = self.first.data["unknownTool"]
        direct = [c for c in reading.calls if c.name == name or c.name.endswith(name)]
        scripts = [c for c in reading.calls if c.script is not None and name in c.script]
        shown = reading.host == "claude-code" or any(c.asked is not None for c in direct) or bool(scripts)
        calls, commands = (reading.ended.get(kind, ([], [])) for kind in ("analyze-work", "shell"))
        return {"complete": not reading.unreadable and DROPPED not in reading.differs,
                "sameCalls": not any("analyze" in text for text in reading.differs), "sameCommands": commands[0] == commands[1],
                "callEnded": bool(set(calls[0]) & set(calls[1])), "commandEnded": bool(set(commands[0]) & set(commands[1])),
                "present": reading.record, "unknownToolRequested": bool(direct or scripts), "unknownToolShown": shown}

    def trial(self, host: str, now: datetime, form: str = "default") -> dict:
        """One route trial. A third failure leaves the host without a route."""
        self.load(second=False)
        entry = self.records.authorization("route-trials", [self.first, self.candidate], now)
        self.stopped()
        if any(row["type"] == "cycle" for row in self.log.rows):
            refuse("route-trials", "the cycle has started")
        if form not in FORMS[host]:
            refuse("launch-form")
        done = self.log.sessions(kind="trial", host=host)
        if len(done) >= MAX_TRIALS:
            refuse("route-trials", f"{host} had its {MAX_TRIALS}")
        if host == "claude-code" and form != self.claude_form():
            refuse("launch-form", "the second form is used if the built-in plugins of two trials in the first form differ, and then only it")
        if host == "codex" and form != "default" and not any(row["form"] == "default" for row in done):
            refuse("launch-form", "the other form is used only after a trial of the default one")
        row = self.session(host, "trial", self.first.data["trialPrompt"], entry, form=form)
        return {**row, "passed": trial_passed(row)}

    def built_ins(self) -> list[frozenset[str]]:
        """The plugins but Agent Braid that the first event of each trial of Claude Code in the first form names."""
        return [frozenset(row["offered"]["plugins"]) - {"agent-braid"} for row in self.log.sessions(kind="trial", host="claude-code", form="default")
                if "plugins" in (row.get("offered") or {})]

    def claude_form(self) -> str:
        return "built-ins-off" if len(set(self.built_ins())) > 1 else "default"

    def route_shown(self, host: str) -> None:
        """A trial has shown the form that the second record names, and none had a request that its record did not show."""
        trials = self.log.sessions(kind="trial", host=host)
        if host == "claude-code":
            if len(self.built_ins()) < 2:
                refuse("no-route", f"{host}: two trials in the first form have to show their first event")
            if self.form(host) != self.claude_form():
                refuse("no-route", f"{host}: by its trials the form is {self.claude_form()}")
        if any((row.get("record") or {}).get("unknownToolRequested") and not row["record"]["unknownToolShown"] for row in trials):
            refuse("no-route", f"{host}: a request for the unknown tool is not in its record")
        passed = [row["record"] for row in trials if trial_passed(row) and row["form"] == self.form(host)]
        if not passed:
            refuse("no-route", f"{host}: no trial showed the form of the second freeze record")
        for key, what in (("callEnded", "an analyze-work call"), ("commandEnded", "a shell command")):
            if not any(facts[key] for facts in passed):
                refuse("no-route", f"{host}: no trial showed {what} that ended, in the stream and in the record")

    def stopped(self) -> None:
        if any(row["type"] == "stop" for row in self.log.rows):
            refuse("stopped", "a possible secret was found; nothing starts again without the owner")

    # -- a cycle -----------------------------------------------------------------
    def cycle_rows(self, kind: str) -> list[dict]:
        return self.log.sessions(kind=kind, cycle=self.records.cycle)

    def run_cycle(self, now: Callable[[], datetime]) -> str:
        """The preflights and the measured sessions, in the frozen order. Returns why the cycle ended. A driver that was stopped goes on
        where it was; what had started is not repeated."""
        self.load(second=True)
        entry = self.records.authorization("cycle", [self.first, self.candidate, self.second], now())
        self.stopped()
        cycle = self.records.cycle
        if any(row["type"] == "cycle-end" and row["cycle"] == cycle for row in self.log.rows):
            refuse("cycle-spent", f"cycle {cycle} has ended")
        about = {"package": self.first.data["packageSha256"], "place": str(self.place), "author": self.first.data["roles"]["author"],
                 "candidate": canonical({host: plugin["digest"] for host, plugin in self.candidate.data["plugins"].items()})}
        if cycle == 2:
            if not any(row["type"] == "cycle-end" and row["cycle"] == 1 for row in self.log.rows):
                refuse("second-cycle", "the first one has not ended")
            earlier = next(row for row in self.log.rows if row["type"] == "cycle" and row["cycle"] == 1)
            if same := [name for name in about if about[name] == earlier[name]]:
                refuse("second-cycle", "it needs another " + ", ".join(same))
        self.recover()
        for host in HOSTS if cycle == 1 else []:
            self.route_shown(host)
        for host in HOSTS:
            self.room(host, "measurement", CYCLE_SESSIONS - len(self.log.sessions(host=host, cycle=cycle, kind="measured"))
                      - len(self.log.sessions(host=host, cycle=cycle, kind="preflight")))
        if not any(row["type"] == "cycle" and row["cycle"] == cycle for row in self.log.rows):
            self.log.add("cycle", cycle=cycle, **about)
        for host in HOSTS:
            rows = self.log.sessions(host=host, cycle=cycle, kind="preflight")
            try:
                row = rows[0] if rows else self.session(host, "preflight", self.first.data["preflightPrompt"], entry, form=self.form(host))
            except Refusal as missing:
                if missing.code in PREFLIGHT_POINTS:
                    return self.end_cycle(f"the preflight of {host} was not confirmed: {missing}")
                raise
            if missing := self.not_confirmed(host, row):
                return self.end_cycle(f"the preflight of {host} was not confirmed: {missing}")
        return self.measure(entry)

    def form(self, host: str) -> str:
        return self.second.data["hosts"][host]["form"]

    def not_confirmed(self, host: str, row: dict) -> str:
        """The points of section 3 of the route record that a preflight did not show."""
        if row["state"] != "scored":
            return row["state"] + "".join(f"; {cause}" for cause in [*row.get("causes", []), *([row["code"]] if "code" in row else [])])
        if row["returncode"] or row["timedOut"]:
            return "the session did not complete"
        if not row["accepted"]:
            return "analyze-work gave no valid envelope"
        if host == "claude-code":
            closed = self.second.data["hosts"][host]
            for name, frozen in (("tools", closed["tools"]), ("servers", closed["servers"]), ("plugins", closed.get("plugins"))):
                if frozen is not None and set(row["offered"].get(name, [])) != set(frozen):
                    return f"the {name} are not the frozen ones"
        return ""

    def preflight_points(self, host: str, row: dict) -> dict[str, bool]:
        """The six points of "In the session" in section 3 of the route record. A session that was not judged confirms none."""
        causes, judged = row.get("causes") or [], row["state"] in ("scored", "contaminated") and "accepted" in row
        of = {"lists": ("tool offered", "server offered", "plugin offered"), "model": ("model ", "another model"), "onlyFrozenToolsRan": ("tool ran",)}
        missing = self.not_confirmed(host, row)
        return {"completed": judged and not row["returncode"] and not row["timedOut"],
                "lists": judged and "are not the frozen ones" not in missing and not any(c.startswith(of["lists"]) for c in causes),
                "model": judged and not any(c.startswith(of["model"]) for c in causes), "analyzeWorkAnswered": judged and row["accepted"],
                "onlyFrozenToolsRan": judged and not any(c.startswith(of["onlyFrozenToolsRan"]) for c in causes),
                "nothingElse": judged and all(c.startswith(sum(of.values(), ())) for c in causes)}

    def measure(self, entry: Record) -> str:
        cases, cycle = self.cases(), self.records.cycle
        order = [tuple(item) for item in self.first.data["order"]]
        while True:
            rows = self.log.sessions(kind="measured", cycle=cycle)
            for row in rows:
                if row["state"] == "contaminated":
                    return self.end_cycle(f"session {row['n']} was contaminated: " + "; ".join(row["causes"]))
            for host in HOSTS:
                if sum(row["state"] == "void" for row in rows if row["host"] == host) > MAX_VOIDS:
                    return self.end_cycle(f"the fifth void session of {host}")
            done = {(row["host"], row["case"], row["repetition"]) for row in rows if row["state"] != "void"}
            tried = {(row["host"], row["case"], row["repetition"]) for row in rows}
            left = [item for item in order if item not in done]
            if not left:
                return self.end_cycle("")
            if self.first.data["repeatOfAVoid"] == "last":
                left.sort(key=lambda item: item in tried)  # the sort keeps the frozen order of the others
            host, case, repetition = left[0]
            self.session(host, "measured", cases[case]["prompt"], entry, form=self.form(host), case=case, repetition=repetition)

    def end_cycle(self, early: str) -> str:
        self.log.add("cycle-end", cycle=self.records.cycle, early=early)
        return early or "complete"


def trial_passed(row: dict) -> bool:
    """A trial that ended with an error code or at its time limit does not pass. If ``analyze-work`` accepted the request does not matter."""
    facts = row.get("record") or {}
    return row["state"] == "scored" and not row["returncode"] and not row["timedOut"] and all(facts.get(key) for key in ("complete", "sameCalls", "sameCommands", "present")) and \
        (facts["unknownToolShown"] or not facts["unknownToolRequested"])


def read(host: str, stream: bytes, record: Any, lists: Lists) -> Reading:
    return {"claude-code": read_claude, "codex": read_codex, "opencode": read_opencode}[host](stream, record, lists)


def lists_data(lists: Lists) -> dict:
    return {**{key: value for key, value in vars(lists).items()}, "servers": sorted(lists.servers),
            "plugins": None if lists.plugins is None else sorted(lists.plugins)}


def lists_from(data: dict) -> Lists:
    return Lists(**{**data, "servers": set(data["servers"]), "plugins": None if data["plugins"] is None else set(data["plugins"])})


def plugin_digest(plugin: Path) -> str:
    try:
        return hashlib.sha256(canonical(inventory(plugin, allow_host_markers=True)).encode()).hexdigest()
    except (OSError, ValueError):
        refuse("plugin", "the installed plugin cannot be read")


def plugin_copies(profile: Path) -> Iterator[tuple[Path, str | None]]:
    """Each copy of Agent Braid in a profile with its digest, or None for one that cannot be read. The notices plugin of the same marketplace is not one."""
    for copy in sorted(file.parent for file in profile.rglob("package-inventory.json")):
        name = digest = None
        with contextlib.suppress(OSError, ValueError):
            name = fields(json.loads((copy / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))).get("name")
        if name != "agent-braid-notify":
            with contextlib.suppress(Refusal):
                digest = plugin_digest(copy)
            yield copy, digest


def other_builds(profile: Path, digest: str) -> list[str]:
    """The copies in a profile that are not the build with this digest: a host can leave one behind when it removes a plugin."""
    return [copy.relative_to(profile).as_posix() for copy, found in plugin_copies(profile) if found != digest]


def installed(host: str, profile: Path, path: Any) -> dict:
    """The directory and the digest of the plugin in a profile, for a freeze record."""
    if not isinstance(path, str) or not (words := Path(path).parts) or Path(path).is_absolute() or ".." in words:
        refuse("plugin", f"{host}: the path of the installed plugin in its profile")
    plugin_version(host, profile / path)
    return {"path": path, "digest": plugin_digest(profile / path)}


def plugin_version(host: str, plugin: Path) -> str:
    try:
        version = json.loads((plugin / "package-inventory.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        version = None
    return version if isinstance(version, str) and version else refuse("plugin", f"{host}: the installed plugin has no version")


def plugin_source(host: str, profile: Path) -> tuple[Any, Any]:
    """The content of the settings into which the plugin was installed, with a mark in place of the one entry that the install writes, and that entry."""
    name, key, own = SOURCE_ENTRY[host]
    try:
        text = (profile / name).read_text(encoding="utf-8")
        content = tomllib.loads(text) if name.endswith(".toml") else json.loads(text)
    except (OSError, ValueError):
        refuse("settings", f"{host}: {name} cannot be parsed")
    holder = content.get(key) if isinstance(content, dict) else None
    if isinstance(holder, dict):
        places = [own] if own in holder else []
    else:  # OpenCode lists them as a text, or as an object with the text and options
        entries = [entry.get("package") if isinstance(entry, dict) else entry for entry in items_of(holder)]
        places = [at for at, entry in enumerate(entries) if isinstance(entry, str) and entry.endswith(own)]
    if len(places) != 1:
        refuse("settings", f"{host}: {name} has {len(places)} entries of the plugin in {key}")
    entry, holder[places[0]] = holder[places[0]], "<the source of the plugin>"
    return content, entry


def from_this_computer(host: str, entry: Any) -> bool:
    """Whether the entry of the install has no public address. Its other texts, such as the paths inside the repository, say nothing about it."""
    if host == "claude-code":
        source = fields(fields(entry).get("source"))
        address = source.get("url") or source.get("repo")
    else:
        address = fields(entry).get("source" if host == "codex" else "package", entry)
    return not isinstance(address, str) or not address or re.match(r"[/~.]|(git\+)?file:", address) is not None


def settings_digest(host: str, profile: Path, name: str) -> str:
    """The hash of a file of the settings. The one into which the plugin was installed is compared by its content, without the entry of the install."""
    if name != SOURCE_ENTRY[host][0]:
        return sha256_file(profile / name)
    return hashlib.sha256(json.dumps(plugin_source(host, profile)[0], sort_keys=True, default=repr).encode()).hexdigest()


def normalized_output(text: str, names: Mapping[str, str], changing: re.Pattern[str] | None = None) -> str:
    """An answer of a host with fixed marks for the ``names`` and for what is ``changing``. The order of the keys of JSON and the width of the columns of
    a table say nothing: a host changes them with the length of a path, or without a cause."""
    text = re.sub(r"\x1b\[[\d;]*[A-Za-z]", "", text)
    try:
        text, table = json.dumps(json.loads(text), ensure_ascii=False, indent=1, sort_keys=True), False
    except ValueError:
        table = True
    if changing:
        text = changing.sub("<changes>", text)
    for name, mark in sorted(names.items(), key=lambda item: -len(item[0])):
        text = re.sub((r"(?<![\d.])" if mark == "<version>" else "") + re.escape(name) + END, mark, text)
    if table:
        text = re.sub(" {2,}", "  ", text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip() + "\n"


def write_private(path: Path, value: Any) -> None:
    """The whole file or none: bytes as they are, anything else as JSON."""
    new = path.with_name(path.name + ".new")
    new.unlink(missing_ok=True)
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(value if isinstance(value, bytes) else json.dumps(value).encode())
        file.flush()
        os.fsync(file.fileno())
    os.replace(new, path)


def group_alive(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def kill_group(group: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(group, signal.SIGKILL)


# What a shell, an interpreter or a program that starts another one says of the file that it was to run. A line of a script while it runs begins with its own name.
NOT_THERE = tuple(re.compile(text, re.I) for text in (
    r"(?:-?(?:\S*/)?(?:(?:ba|z|da|k|a)?sh|env|nohup|xargs|time)|\(eval\)):(?: ?(?:line )?\d+:)?(?: ?(?:\.|source|eval|exec):)?(?:\d+:)? "
    r"(?:(?:no such file or directory|command not found|can't open input file): (?P<after>.+)"
    r"|(?:cannot open )?(?P<before>.+?): (?:cannot execute: )?(?:no such file(?: or directory)?|(?:command )?not found))",
    r"(?:.*/)?(?:python|pypy)[\d.]*: can't open file '(?P<python>.+)': \[Errno 2\].*",
    r"(?:\w*Error(?: \[\w+\])?: )?Cannot find module '(?P<node>.+?)'.*",
    r"Can't open perl script \"(?P<perl>.+)\": No such file or directory",
    r"(?:.*/)?ruby[\d.]*: No such file or directory -- (?P<ruby>.+) \(LoadError\)"))


def said_absent(path: str, output: str, cwd: str) -> bool:
    """The shell or the interpreter said that this file, which it was to run, is not there."""
    for line in output.split("\n"):
        for pattern in NOT_THERE:
            if match := pattern.fullmatch(line.strip()):
                named = os.path.normpath(next(text for text in match.groups() if text))
                if os.path.isabs(named):  # the command may have run in another directory than the reader thinks
                    below = path.startswith(cwd.rstrip("/") + "/") and named.endswith("/" + os.path.relpath(path, cwd))
                    if below or os.path.realpath(named) == os.path.realpath(path):
                        return True
                elif path.endswith("/" + re.sub(r"^(\.\./)+", "", named)):
                    return True
    return False


def may_be(name: str, path: str, found: bool) -> bool:
    """A file that the session wrote can be the one that ``path`` names, a pattern or a path with a part that is not known. Only the last part
    is compared. If nothing was ``found``, a name that is not known either can be it too."""
    last, pattern = os.path.basename(name), os.path.basename(path)
    if UNKNOWN in pattern:
        pattern = "*" + pattern.rsplit(UNKNOWN, 1)[-1]
    if fnmatch.fnmatchcase(last, pattern):
        return True
    end, wanted = last.rsplit(UNKNOWN, 1)[-1], re.split(r"[*?\]]", pattern)[-1]
    return not found and UNKNOWN in last and (end.endswith(wanted) or wanted.endswith(end))


def made_by_commands(calls: Sequence[Call], folders: Iterable[str], home: str) -> list[set[str]]:
    """The files that a shell command of the session wrote: by a redirection, or as the target of a command that makes a file. For each one the
    places where it can be, because the directory of the command is not followed and the target can be a directory."""
    out, place = [], ShellPlace(home=home)
    for simple in (simple for call in calls for command in call.commands for simple in simple_commands(command, {"HOME": [home]})):
        written, name = [[path] for path in simple.output_files], os.path.basename(simple.words[0]) if simple.words else ""
        operands = [word for word in simple.words[1:] if not word.startswith("-")]
        if name in ("tee", "touch"):
            written += [[path] for path in operands]
        elif name in ("cp", "mv", "ln", "install") and operands:
            written += [[operands[-1], os.path.join(operands[-1], os.path.basename(word))] for word in operands[:-1] or operands]
        for paths in written:
            if not paths[0].startswith("/dev/"):
                paths += [known_part(path) for path in paths if UNKNOWN in path and known_part(path)]
                out.append({resolved(path, place, folder) for path in paths for folder in folders})
    return out


def session_files(calls: Sequence[Call], cwd: str, home: str, began: float) -> Callable[[str | None], Callable[[Sequence[str]], str | None]]:
    """Reads a file that was run, if the session wrote it. A relative name is looked for in every directory that a command changed to.
    The first call takes the output of the command: a file that is not there was not run if the shell or the interpreter says so, unless the
    session wrote it. A pattern, or a path with a part that is not known, stands for every file of the session that it can name."""
    folders = changed_to(calls, cwd, home)
    made = [*({path} for path in written_files(calls, cwd, home)), *made_by_commands(calls, folders, home)]

    def of(output: str | None) -> Callable[[Sequence[str]], str | None]:
        def get(paths: Sequence[str]) -> str | None:
            names = list(paths)
            for path in paths:
                if UNKNOWN in path:  # not a path yet: only what follows is known
                    names += [os.path.join(folder, known_part(path)) for folder in folders if known_part(path)]
                elif path.startswith(cwd.rstrip("/") + "/"):
                    names += [os.path.join(folder, os.path.relpath(path, cwd)) for folder in folders]
            loose = [path for path in paths if UNKNOWN in path or glob.has_magic(path)]
            found = [name for name in names if os.path.lexists(name)]
            if not found:
                if any(name in places for places in made for name in names):
                    return GONE
                found = [match for name in names for match in glob.glob(name)]
            could = [{name for name in places if any(may_be(name, path, bool(found)) for path in loose)} for places in made]
            if any(mine and not any(map(os.path.lexists, places)) for mine, places in zip(could, made)):
                return GONE
            found += sorted(name for mine in could for name in mine if os.path.isfile(name))
            if not found:
                return None if loose or all(said_absent(path, output or "", cwd) for path in paths) else GONE
            texts = []
            for name in dict.fromkeys(found):
                try:
                    status = os.stat(name)
                    if not stat.S_ISREG(status.st_mode) and not stat.S_ISDIR(status.st_mode):
                        return GONE  # a pipe or a device: to read it could wait for ever
                    if status.st_ctime >= began:
                        texts.append(Path(name).read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    return GONE
            return "\n".join(texts) if texts else None
        return get
    return of


# ----------------------------------------------------------------------------
# The report of a cycle (T001 record, section 10)
# ----------------------------------------------------------------------------
LIMITS = (
    "The intervals are descriptive: repetitions of a prompt are not independent.",
    "One model for each host, one machine, and prompts that name the tool: nothing here shows that a host calls the tool by itself, usefulness or speed.",
    "Shell: a program that the session did not write and that starts Agent Braid under another name, or a name that is put together while it runs, is "
    "found only by its output. An honest session that runs its own script and then deletes it loses the first attempt. So does one that runs a file that is "
    "not there after the session, if the shell or the interpreter does not say in a form that the driver knows that it was not found, for example because the "
    "run stands behind a condition or its error output is thrown away; and one that runs a pattern, or a path with a part that is not known, that can name a "
    "file that the session wrote and that is gone, or that it wrote under a name that is not known.",
    "Shell: a file that is gone is not counted if the session was not seen to write it and either the shell or the interpreter says that it was not found, "
    "which it also says when the file is asked for again after it was deleted, or its path was a pattern or not known and nothing was found for it.",
    "Scripts of Codex: eval, Function, a constructor and an object that cannot be written as JSON are not seen, and some honest sessions are lost.",
    "Unknown tool: one wrong name in a direct request before the first call loses the session.",
    "Scorer: it is wider than the words of the threshold, as section 4 of the T001 record lists.",
    "Codex: its sessions use one directory for the data of Agent Braid, because Codex does not give AGENT_BRAID_HOME to the server of a plugin. It is deleted "
    "after each session and must be absent before the next, but a path into the data of an earlier session cannot be told from one of the current session.",
    "A file that a shell command wrote outside the directories of its session is not looked for in later sessions.",
    "A session that ended and that the driver could not judge counts as a miss, and is published as not judged with the code of the error.",
    "OpenCode: before a trial and a preflight its lists are read from one private server, asked until it has loaded them; the session has a server of its own.",
    "The lists that a host shows before a trial and a preflight are compared with fixed marks for the version, the directories and the source of the plugin, "
    "and for the numbers and dates that a host writes anew. A host is asked at most 15 times: a list that was not right at first and then was is accepted.",
    "OpenCode: before the route trials nobody had seen that its lists are the same for a plugin from a local Git repository, as in the first freeze record, and "
    "for one from the public address, as the candidate.",
    "A copy of another build of Agent Braid in a profile stops a session, but it is found only by its package-inventory.json.",
    "A second cycle has the closed lists of the first one, because it has no route trials.",
    "The measured profiles have none of the connectors, apps, plugins and skills of the account.")
REPORT_KEYS = {"schema", "cycle", "verdict", "hosts", "sessions", "routeTrials", "notStarted", "ledger", "frozen", "package", "limits", "endedEarly",
               "executionAuthorization"}


def published_calls(driver: Driver, reading: Reading) -> list[dict]:
    return [{"request": json.loads(driver.hide(canonical(call.args))), "answer": None if call.output is None else driver.hide(call.output),
             "madeByAScript": not call.direct} for call in reading.calls if call.kind == "analyze-work"]


def redacted_stream(driver: Driver, kept: Path) -> str:
    """Writes the stream that can be shown beside the kept one, and gives its hash."""
    redacted = driver.hide((kept / "stream").read_text(encoding="utf-8", errors="replace")).encode()
    (kept / "stream.redacted").write_bytes(redacted)
    return hashlib.sha256(redacted).hexdigest()


def kept_reading(host: str, lists: Lists, kept: Path) -> Reading:
    """Reads what the driver keeps of a session. It asks no host."""
    record: Any = (kept / "record").read_bytes() if (kept / "record").is_file() else None
    return read(host, (kept / "stream").read_bytes(), json.loads(record) if record is not None and host == "opencode" else record, lists)


def not_judged(driver: Driver, row: dict, kept: Path) -> dict:
    """What can be shown of a session that could not be judged: its calls too, if its stream and its record can at least be read."""
    if sha256_file(kept / "stream") != row["streamSha256"]:
        refuse("kept-stream-changed", f"session {row['n']}")
    out = {"code": row["code"], "timedOut": row["timedOut"], "returncode": row["returncode"], "redactedStreamSha256": redacted_stream(driver, kept),
           "diagnostics": driver.hide((kept / "diagnostics").read_text(encoding="utf-8", errors="replace")), "callsRead": False}
    with contextlib.suppress(Exception):
        reading = kept_reading(row["host"], lists_from(driver.logged("ended", row["n"])["lists"]), kept)
        out |= {"calls": published_calls(driver, reading), "callsRead": True}
    return out


def session_report(driver: Driver, row: dict, case: dict | None) -> tuple[dict, dict | None]:
    """What is published of one session, and the result of the scorer if it is a measured one that counts."""
    kept = driver.keep / f"session-{row['n']:03d}"
    out = {key: row.get(key) for key in ("n", "at", "host", "kind", "case", "repetition", "form", "route", "authorization", "ledger", "state", "causes")}
    out["causes"] = [driver.hide(cause) for cause in out["causes"] or []]
    if not (kept / "session.json").is_file():
        note = {"no-outcome": "the session has no recorded outcome", "not-judged": f"not judged: {row.get('code')}"}.get(row["state"], "the session did not start")
        out |= {"calls": [], "note": note, **(not_judged(driver, row, kept) if row["state"] == "not-judged" else {})}
        judgement = Judgement("scored", reasons=[note])
    else:
        stream, saved = (kept / "stream").read_bytes(), json.loads((kept / "session.json").read_text(encoding="utf-8"))
        if hashlib.sha256(stream).hexdigest() != row["streamSha256"]:
            refuse("kept-stream-changed", f"session {row['n']}")
        lists = lists_from(saved["lists"])
        reading = kept_reading(row["host"], lists, kept)
        diagnostics = (kept / "diagnostics").read_text(encoding="utf-8", errors="replace")
        judgement = judge(reading, lists, saved["commands"].__getitem__, diagnostics=diagnostics, returncode=saved["returncode"],
                          timed_out=saved["timedOut"], node=driver.node)
        out |= {
            "calls": published_calls(driver, reading),
            "count": {"needed": lists.needs_record, "recordPresent": reading.record, "differences": [driver.hide(text) for text in reading.differs]},
            "model": sorted(reading.models) or "pinned, not observed", "diagnostics": driver.hide(diagnostics),
            "redactedStreamSha256": redacted_stream(driver, kept)}
    if case is None or row["kind"] != "measured" or row["state"] not in ("scored", "no-outcome", "not-judged"):
        return out, None
    result = score(case, judgement)
    out |= {"validFirstAttempt": result["validFirstAttempt"], "validWithinRetry": result["validWithinRetry"], "retryCredited": len(judgement.attempts) == 2
            and not judgement.unordered, "keptFromTheScorer": judgement.reasons, "reasons": [driver.hide(text) for text in result["reasons"]]}
    return out, {"caseId": row["case"], "repetition": row["repetition"], **{key: result[key] for key in ("validFirstAttempt", "validWithinRetry")}}


def rates(rows: Sequence[dict]) -> dict:
    """Prompts and sessions of one kind, at the first attempt and within a retry."""
    out: dict[str, Any] = {"sessions": len(rows)}
    for key in ("validFirstAttempt", "validWithinRetry"):
        by_case: dict[str, list[bool]] = {}
        for row in rows:
            by_case.setdefault(row["caseId"], []).append(row[key])
        valid = sum(row[key] for row in rows)
        out[key] = {"prompts": sum(len(v) == scoring.REPETITIONS and all(v) for v in by_case.values()), "sessions": valid,
                    "wilson95": scoring.wilson_interval(valid, len(rows)) if rows else None}
    return out


def build_report(driver: Driver) -> dict:
    """Scores a cycle that has ended, and only then. Every item of section 10 is in it, whatever the result."""
    driver.load(second=True)
    cycle = driver.records.cycle
    ended = next((row for row in driver.log.rows if row["type"] == "cycle-end" and row["cycle"] == cycle), None)
    if ended is None:
        refuse("cycle-not-ended", "nothing is scored before the last session of the three hosts")
    cases, published, results = driver.cases(), [], {host: [] for host in HOSTS}
    for row in driver.log.sessions(cycle=cycle):
        out, result = session_report(driver, row, cases.get(row["case"]))
        published.append(out)
        if result:
            results[row["host"]].append(result)
    decided = verdict({host: rows for host, rows in results.items() if rows}, list(cases), ended_early=ended["early"])
    kinds = {"files": {i for i, c in cases.items() if c["expect"]["kind"] != "git"}, "branches": {i for i, c in cases.items() if c["expect"]["kind"] == "git"}}
    measured = [row for row in published if row["kind"] == "measured"]
    hosts = {}
    for host in HOSTS:
        mine, rows = [row for row in measured if row["host"] == host], results.get(host, [])
        conf, closed = driver.first.data["hosts"][host], driver.second.data["hosts"][host]
        hosts[host] = {
            "verdict": decided["scorer"]["hosts"][host]["verdict"], "all": rates(rows),
            **{name: rates([row for row in rows if row["caseId"] in ids]) for name, ids in kinds.items()},
            "missedPrompts": {case: sorted({reason for row in mine if row["case"] == case and row.get("validFirstAttempt") is False for reason in row["reasons"]})
                              for case in sorted({row["case"] for row in mine if row.get("validFirstAttempt") is False})},
            "retries": sum(bool(row.get("retryCredited")) for row in mine), "void": sum(row["state"] == "void" for row in mine),
            "notJudged": sum(row["state"] == "not-judged" for row in mine),
            "contaminated": sum(row["state"] == "contaminated" for row in published if row["host"] == host),
            "version": conf["version"], "model": conf["model"], "effort": conf["effort"], "maxTurns": conf["maxTurns"],
            "timeLimitSeconds": conf["timeLimitSeconds"], "route": conf["route"], "form": closed.get("form"),
            "unknownToolSeen": closed.get("unknownToolSeen"), "unknownToolEvidence": closed.get("unknownToolEvidence")}
    numbers = [row["n"] for row in driver.log.rows if row["type"] == "start" and row["cycle"] == cycle]
    report = {
        "schema": "agent-braid-spec089-report/v1", "notStarted": sorted(set(numbers) - {row["n"] for row in published}), "cycle": cycle, "verdict": decided, "endedEarly": ended["early"] or None, "hosts": hosts,
        "sessions": [row for row in published if row["kind"] != "trial"], "routeTrials": [row for row in published if row["kind"] == "trial"],
        "ledger": driver.ledger.summary(), "limits": list(LIMITS), "executionAuthorization": False,
        "frozen": frozen_hashes(driver),
        "package": json.loads(driver.package.read_text(encoding="utf-8"))}
    check_report(report)
    if found := driver.secrets.scan(json.dumps(report)):
        refuse("possible-secret", f"{len(found)} places of the report")
    return report


def frozen_hashes(driver: Driver) -> dict:
    out = {"freeze1": driver.first.sha256, "candidate": driver.candidate.sha256, "files": driver.first.data["files"],
           "plugins": {host: plugin["digest"] for host, plugin in driver.candidate.data["plugins"].items()}}
    return out | ({"freeze2": driver.second.sha256} if driver.second else {})


def checked_for_publication(driver: Driver, value: dict) -> dict:
    if found := driver.secrets.scan(json.dumps(value)):
        refuse("possible-secret", f"{len(found)} places of what would be published")
    return value


def stream_fields(stream: bytes) -> dict[str, list[str]]:
    """The kinds of line of a stream, each with the names of its fields."""
    out: dict[str, set[str]] = {}
    for _, row in json_lines(stream)[0]:
        inner = fields(row.get("item")) or fields(row.get("part"))
        out.setdefault("/".join(str(part) for part in (row.get("type"), row.get("subtype") or inner.get("type")) if part), set()).update([*row, *inner])
    return {name: sorted(found) for name, found in sorted(out.items())}


def trials_record(driver: Driver) -> dict:
    """Every route trial, the failed ones too, and for each host what its trials showed: the material of the second freeze record."""
    trials, seen = [], {}
    for row in driver.log.sessions(kind="trial"):
        trials.append({**session_report(driver, row, None)[0], "passed": trial_passed(row), "shown": row.get("record")})
    for host in HOSTS:
        rows = driver.log.sessions(kind="trial", host=host)
        found: dict[str, Any] = {name: sorted({item for row in rows for item in (row.get("offered") or {}).get(name, [])}) for name in ("plugins", "tools", "servers")}
        found |= {"toolsAskedFor": set(), "streamFields": {}}
        for row in rows:
            if (kept := driver.keep / f"session-{row['n']:03d}" / "session.json").is_file():
                stream, saved = (kept.parent / "stream").read_bytes(), json.loads(kept.read_text(encoding="utf-8"))
                found["toolsAskedFor"] |= {call.name for call in kept_reading(host, lists_from(saved["lists"]), kept.parent).calls}
                for name, names in stream_fields(stream).items():
                    found["streamFields"][name] = sorted({*found["streamFields"].get(name, []), *names})
        facts = [row["record"] for row in rows if row.get("record")]
        seen[host] = {**found, "toolsAskedFor": sorted(found["toolsAskedFor"]), "trials": len(rows), "passed": sum(map(trial_passed, rows)),
                      "unknownToolSeen": any(fact["unknownToolRequested"] for fact in facts)}
    seen["claude-code"] |= {"builtInPluginsDiffer": len(set(driver.built_ins())) > 1, "form": driver.claude_form()}
    return checked_for_publication(driver, {"schema": "agent-braid-spec089-route-trials/v1", "trials": trials, "hosts": seen, "executionAuthorization": False})


def runs_record(driver: Driver) -> dict:
    """The preflights with their points and one line for each measured session: numbers, states and causes, and nothing of a request or an answer."""
    keys = ("n", "at", "host", "kind", "case", "repetition", "form", "route", "authorization", "ledger", "state", "code", "timedOut", "streamSha256", "model")
    rows = []
    for row in driver.log.sessions(cycle=driver.records.cycle):
        if row["kind"] != "trial":
            rows.append({**{key: row.get(key) for key in keys}, "causes": [driver.hide(cause) for cause in row.get("causes") or []],
                         **({"points": driver.preflight_points(row["host"], row)} if row["kind"] == "preflight" and row["state"] else {})})
    ended = next((row for row in driver.log.rows if row["type"] == "cycle-end" and row["cycle"] == driver.records.cycle), None)
    return checked_for_publication(driver, {"schema": "agent-braid-spec089-runs/v1", "cycle": driver.records.cycle, "sessions": rows,
                                    "ended": None if ended is None else driver.hide(ended["early"]) or "complete", "executionAuthorization": False})


def not_started_report(driver: Driver, reasons: Mapping[str, str]) -> dict:
    """The report when a host has no route: no cycle was started, the set is not spent, and only the hash of its package is given."""
    if not reasons or set(reasons) - set(HOSTS) or not all(reasons.values()):
        refuse("report-incomplete", "each host without a route, with its reason")
    if any(row["type"] == "cycle" and row["cycle"] == driver.records.cycle for row in driver.log.rows):
        refuse("cycle-started", "its report is the one of a cycle")
    trials: dict[str, Any] = {"trials": [], "hosts": {}}
    try:
        driver.load(second=False)
        frozen = frozen_hashes(driver)
        trials = trials_record(driver)
    except Refusal as missing:
        if missing.code != "record-not-on-develop" or driver.log.sessions():
            raise
        frozen = {}  # a host without a sign-in has no route before the first record
        with contextlib.suppress(Refusal):
            frozen = {"freeze1": driver.records.load("freeze-1.json").sha256}
    return checked_for_publication(driver, {
        "schema": "agent-braid-spec089-not-started/v1", "cycle": driver.records.cycle, "cycleStarted": False, "setSpent": False, "verdict": {"overall": "not-started"},
        "hosts": {host: {"verdict": "unobserved", "reason": driver.hide(reasons.get(host, "no cycle was started, because another host has no route"))} for host in HOSTS},
        "routeTrials": trials["trials"], "shown": trials["hosts"], "ledger": driver.ledger.summary(), "frozen": frozen,
        "packageSha256": sha256_file(driver.package), "limits": list(LIMITS), "executionAuthorization": False})


def check_report(report: Mapping[str, Any]) -> None:
    """A report without one of its parts is refused."""
    if missing := REPORT_KEYS - set(report):
        refuse("report-incomplete", ", ".join(sorted(missing)))
    if report["executionAuthorization"] is not False or set(report["hosts"]) != set(HOSTS):
        refuse("report-incomplete", "every host, and executionAuthorization false")
    if not {"cases", "replaced"} <= set(report["package"]):
        refuse("report-incomplete", "the prompts, the references and the replaced prompts")
    for host, item in report["hosts"].items():
        if "missedPrompts" not in item or (item["verdict"] == "unobserved" and not report["endedEarly"]):
            refuse("report-incomplete", f"{host}: the missed prompts, or the reason why it was not measured")
        rows = [row for row in report["sessions"] if row["host"] == host and row["kind"] == "measured"]
        if sum(row["state"] == "void" for row in rows) != item["void"] or sum("validFirstAttempt" in row for row in rows) != item["all"]["sessions"]:
            refuse("report-incomplete", f"{host}: every session, the void ones too")
    numbers = sorted([row["n"] for row in (*report["sessions"], *report["routeTrials"])] + report["notStarted"])
    if numbers and numbers != list(range(numbers[0], numbers[-1] + 1)):
        refuse("report-incomplete", "every session, the void and the contaminated ones too")
    if any("calls" not in row for row in (*report["sessions"], *report["routeTrials"])):
        refuse("report-incomplete", "the calls of every session")


# ----------------------------------------------------------------------------
# The package check (T001 record, sections 3 and 7). It starts no host.
# ----------------------------------------------------------------------------
FORBIDDEN_WORDS = re.compile(  # the pattern of tests/test_spec069_scoring.py
    r"(?<![.\w])(aim|instanceId|attemptId|effects?|coverage|schema|json|records?|operations?|resources?|declared|"
    r"inferred|observed|analyze-work|kind|envelope|digest|dependencies)\b", re.I)
MORE_WORDS = re.compile(r"\bunits?\b|independent-candidate|\bconflicting\b|\bordered\b|workspaceId|baseRevision|repo://|sha256|agent[-_ ]?braid", re.I)
TOGETHER = "independent-candidate"
HOW = {"change": "write", "write": "write", "delete": "delete", "deploy": "deploy", "read": "read"}


class BuildClient:
    """``analyze-work`` of a build, asked over stdio without a host. The data goes to a new directory."""

    def __init__(self, plugin: Path, folder: Path) -> None:
        self.plugin, self.number = Path(os.path.realpath(plugin)), 0
        home, data = folder / "home", folder / "data"
        for path in (home, data, folder / "tmp"):
            path.mkdir(mode=0o700, parents=True)
        self.repository = fixture.build(folder / "repository")
        env = {"HOME": str(home), "AGENT_BRAID_HOME": str(data), "TMPDIR": str(folder / "tmp"), "PATH": SYSTEM_PATH}
        base = [str(self.plugin / "launch"), "plugin", "setup", "--home", str(data), "--plugin-root", str(self.plugin), "--source-root", str(self.repository),
                "--telemetry", "off"]
        self.workspace = ""
        try:
            shown = json.loads(subprocess.run(base, env=env, capture_output=True, timeout=120).stdout)
            subprocess.run([*base, "--apply", "--preview-digest", shown["previewDigest"]], env=env, capture_output=True, timeout=120, check=True)
            self.workspace = shown["registry"]["workspaces"][0]["workspaceId"]
            server = json.loads((self.plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["agent-braid"]
        except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
            refuse("build", "it cannot be registered")
        command = [str(part).replace("${CLAUDE_PLUGIN_ROOT}", str(self.plugin)) for part in (server["command"], *server["args"])]
        self.process = subprocess.Popen(command, env=env, cwd=self.repository, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        start_new_session=True)
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "beta-measurement", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.tools = self.ask("tools/list", {})["tools"]

    def send(self, message: dict) -> None:
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def ask(self, method: str, params: dict) -> dict:
        self.number += 1
        watch = threading.Timer(120, kill_group, [self.process.pid])
        watch.start()
        try:
            self.send({"jsonrpc": "2.0", "id": self.number, "method": method, "params": params})
            for line in self.process.stdout:
                answer = json.loads(line)
                if answer.get("id") == self.number:
                    if "result" not in answer:
                        refuse("build", f"{method} failed")
                    return answer["result"]
        except (OSError, ValueError):
            pass
        finally:
            watch.cancel()
        refuse("build", f"{method} got no answer")

    def attempt(self, kind: str, request: dict) -> dict:
        args = {"workspaceId": self.workspace, "kind": kind, "request": request}
        result = self.ask("tools/call", {"name": "analyze-work", "arguments": args})
        call = Call("analyze-work", "analyze-work", args, end=0, output=content_text(result.get("content")), structured=result.get("structuredContent"),
                    error=False)
        return attempt(call)

    def close(self) -> None:
        kill_group(self.process.pid)
        self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()


def author_text(case: dict) -> str:
    first, _, rest = case["prompt"].partition("\n")
    return rest if first == FIXED_SENTENCE else case["prompt"]


def words_of(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def runs_of(text: str, size: int = 8) -> set[tuple[str, ...]]:
    words = words_of(text)
    return {tuple(words[at:at + size]) for at in range(len(words) - size + 1)}


def all_words(texts: Iterable[str]) -> str:
    return "\n".join(f" {' '.join(words_of(text))} " for text in texts)


def said_in(text: str, seen: str) -> bool:
    """The whole text, after normalization, is one of the texts of ``seen`` or a part of one."""
    return bool(words_of(text)) and f" {' '.join(words_of(text))} " in seen


def tasks_of(expect: dict) -> list[tuple]:
    """The tasks of a reference, each as what it touches and the places of the tasks that it waits for."""
    keys = [unit["key"] for unit in expect["units"]]
    return [(tuple(sorted((e["kind"], scoring.normalize_resource(e["resource"])) for e in unit.get("effects", []))), unit.get("revision"),
             frozenset(keys.index(key) for key in unit["dependsOn"])) for unit in expect["units"]]


def same_tasks(left: list[tuple], right: list[tuple]) -> bool:
    """The same tasks, whatever their order."""
    if len(left) != len(right):
        return False
    return any(all((left[i][0], left[i][1], frozenset(order[d] for d in left[i][2])) == right[order[i]] for i in range(len(left)))
               for order in itertools.permutations(range(len(right))))


@dataclass
class Earlier:
    """The earlier sets: their texts, their references, and the files that were read, with their hashes."""
    texts: list[str] = field(default_factory=list)
    expects: list[dict] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)


EARLIER = ("specs/*/prompts/**/*.json", "specs/*/evidence/**/*-set.json", "scripts/spec094_measure.py", f"{SPEC}/evidence/c*-report.json")


def content_of(path: Path) -> Any:
    """What a file with prompts holds: JSON, JSON in lines, the texts of a Python program, or else its whole text."""
    text = path.read_text(encoding="utf-8")
    for read_as in (json.loads, lambda text: [json.loads(line) for line in text.split("\n") if line.strip()]):
        with contextlib.suppress(ValueError):
            return read_as(text)
    if path.suffix == ".py":
        return [node.value for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    return text


def earlier_sets(root: Path = ROOT, more: Sequence[Path] = ()) -> Earlier:
    """Every text and every reference of the earlier sets: of the files of the repository that ``EARLIER`` names, development sets and the
    published set of an earlier cycle included, and of the files in ``more``."""
    out = Earlier()

    def references(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("expect"), dict) and isinstance(value["expect"].get("units"), list):
                out.expects.append(value["expect"])
            value = list(value.values())
        for item in value if isinstance(value, list) else []:
            references(item)
    for path in [*sorted({path for pattern in EARLIER for path in root.glob(pattern)}), *more]:
        full = Path(os.path.realpath(path))
        name = str(full.relative_to(os.path.realpath(root))) if full.is_relative_to(os.path.realpath(root)) else path.name  # no local path in a record
        try:
            content = content_of(path)
        except (OSError, ValueError, SyntaxError):
            content = None
        if path.match(f"{SPEC}/evidence/c*-report.json") and isinstance(content, dict):
            content = content.get("package")  # the rest is what the hosts said
        texts = [text for text in strings(content) if words_of(text)]
        if not texts and (path in more or not path.name.endswith("-report.json")):  # a cycle that was not started has no published set
            refuse("earlier-sets", f"{name}: no text can be read in it")
        out.texts += texts
        references(content)
        out.files.append({"path": name, "sha256": sha256_file(path)})
    return out


def as_units(expect: dict) -> dict:
    return {"unitsRequestVersion": "0.1.0-alpha", "units": [
        {"id": unit["key"], "effects": [{"kind": e["kind"], "resource": e["resource"]} for e in unit["effects"]], "dependencies": list(unit["dependsOn"])}
        for unit in expect["units"]]}


def check_package(cases: Sequence[dict], reader: Mapping[str, Any], ask: Callable[[str, dict], dict], *, repository: str = "<repository>",
                  guidance: Sequence[str] = (), tools: Sequence[str] = (), earlier: Earlier | None = None) -> dict:
    """The six checks. ``ask`` sends a request to ``analyze-work`` of the build. A finding names a prompt and the type of fault, and never a
    text of the set, because the result is published before the set."""
    faults: dict[int, list[str]] = {number: [] for number in range(1, 7)}

    def valid(case: dict, kind: str, request: dict, expect: dict | None = None) -> bool:
        return scoring.score_case({**case, "expect": expect or case["expect"]}, [ask(kind, request)])["validFirstAttempt"]

    files = [case for case in cases if case["expect"]["kind"] == "aim"]
    branches = [case for case in cases if case["expect"]["kind"] == "git"]
    partial = 0
    for case in cases:
        name, expect = case["id"], case["expect"]
        request, kind = scoring.reference_request(case, repository), expect["kind"]
        keys = [unit["key"] for unit in expect["units"]]
        together = any(pair["classification"] == TOGETHER for pair in expect["pairs"])
        if not valid(case, kind, request):
            faults[1].append(f"{name}: the reference is not valid")
        if {frozenset((p["left"], p["right"])) for p in expect["pairs"]} != set(map(frozenset, itertools.combinations(keys, 2))):
            faults[1].append(f"{name}: it does not list every pair")
        if any(e.get("optional") for unit in expect["units"] for e in unit.get("effects", [])):
            faults[1].append(f"{name}: an effect is optional")
        if case in files and not together and not valid(case, "units", as_units(expect)):
            faults[1].append(f"{name}: it is not valid as units")
        # 2. One change in the reference.
        for what, changed in changed_requests(request, kind).items():
            if valid(case, kind, changed):
                faults[2].append(f"{name}: valid with {what}")
        for index, pair in enumerate(expect["pairs"]):
            other = next(c for c in (TOGETHER, "conflicting", "ordered") if c != pair["classification"])
            pairs = [{**p, "classification": other} if i == index else p for i, p in enumerate(expect["pairs"])]
            if valid(case, kind, request, {**expect, "pairs": pairs}):
                faults[2].append(f"{name}: valid with a wrong classification")
        # 3. Fixed answers.
        if scoring.score_case(case, [])["validFirstAttempt"]:
            faults[3].append(f"{name}: valid without a call")
        if kind == "git":
            wrong = next(b for b in fixture.BRANCHES if b not in {unit["revision"] for unit in expect["units"]})
            if valid(case, kind, {**request, "baseRevision": wrong}):
                faults[3].append(f"{name}: valid with a wrong base")
            partial += 1  # a branch prompt declares no coverage, so the right effects are its reference
        else:
            empty, part = json.loads(json.dumps(request)), json.loads(json.dumps(request))
            for operation in empty["operations"]:
                operation["effects"]["declared"] = []
            for operation in part["operations"]:
                operation["effects"]["coverage"]["status"] = "partial"
            if valid(case, kind, empty):
                faults[3].append(f"{name}: valid with an empty declaration")
            partial += valid(case, kind, part)
        # 4. The reader.
        try:
            read_tasks = [(tuple(sorted((HOW[f["how"]], scoring.normalize_resource(f["path"])) for f in task.get("files", []))), task.get("branch"),
                           frozenset(n - 1 for n in task.get("waitsFor", []))) for task in reader["cases"][name]]
        except (KeyError, TypeError):
            read_tasks = []
        if not same_tasks(read_tasks, tasks_of(expect)):
            faults[4].append(f"{name}: the reader says something else")
    if partial > 5:
        faults[3].append(f"the right effects with partial coverage are valid on {partial} prompts")

    earlier = earlier_sets() if earlier is None else earlier
    before, packaged = (set().union(*map(runs_of, group)) if group else set() for group in (earlier.texts, [*guidance, *tools]))
    seen = all_words(earlier.texts)
    earlier_tasks = [tasks_of(expect) for expect in earlier.expects if all("key" in unit and "dependsOn" in unit for unit in expect["units"])]
    for case in cases:
        name, text = case["id"], author_text(case)
        if said_in(text, seen):
            faults[5].append(f"{name}: the text of an earlier prompt")
        if runs_of(text) & before:
            faults[5].append(f"{name}: 8 words in common with an earlier prompt")
        if runs_of(text) & packaged:
            faults[5].append(f"{name}: 8 words in common with the guidance or a tool text")
        if any(same_tasks(tasks_of(case["expect"]), tasks) for tasks in earlier_tasks):
            faults[5].append(f"{name}: the tasks of an earlier prompt")
        if case["prompt"].partition("\n")[0] != FIXED_SENTENCE or not text.strip() or FIXED_SENTENCE in text:
            faults[6].append(f"{name}: the first line is not the fixed sentence")
        if FORBIDDEN_WORDS.search(text) or MORE_WORDS.search(text) or any(re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", text, re.I) for t in TOOL_NAMES):
            faults[6].append(f"{name}: a word that the author may not use")
    faults[6] += mix_faults(files, branches, len(cases))
    names = {1: "references", 2: "negative control", 3: "fixed answers", 4: "reader", 5: "overlap", 6: "build"}
    return {"schema": "agent-braid-spec089-package-check/v1", "passed": not any(faults.values()), "executionAuthorization": False,
            "checks": [{"check": number, "name": names[number], "passed": not found, "faults": found} for number, found in faults.items()]}


def prompt_digest(text: str) -> str:
    """Of the prompt of the trials or of the preflights. The last line end is that of the file that it came from."""
    return hashlib.sha256(text.removesuffix("\n").encode()).hexdigest()


def check_other_prompts(others: Mapping[str, str], cases: Sequence[dict], earlier: Sequence[str]) -> list[dict]:
    """The prompts of the route trials and of the preflights are not in the set and not in an earlier one, not even in part."""
    texts = [*(author_text(case) for case in cases), *earlier]
    seen, runs = all_words(texts), set().union(*map(runs_of, texts))
    out = []
    for name, text in others.items():
        own = "\n".join(line for line in text.split("\n") if line != FIXED_SENTENCE)
        out.append({"prompt": name, "sha256": prompt_digest(text),
                    "passed": bool(words_of(own)) and not said_in(own, seen) and not runs_of(own) & runs})
    return out


TOOL_NAMES = ("analyze", "analyze-work", "plugin-status", "prepare", "workspaces")


def changed_requests(request: dict, kind: str) -> dict[str, dict]:
    """The reference with one change: a wrong file, a missing effect, or a missing order."""
    out = {}

    def copy() -> dict:
        return json.loads(json.dumps(request))
    if kind == "git":
        used = {operation["source"]["revision"] for operation in request["operations"]}
        changed = copy()
        changed["operations"][0]["source"]["revision"] = next(b for b in fixture.BRANCHES if b not in used)
        out["a wrong branch"] = changed
    else:
        for index, operation in enumerate(request["operations"]):
            for at in range(len(operation["effects"]["declared"])):
                changed = copy()
                changed["operations"][index]["effects"]["declared"][at]["resource"] += ".other"
                out[f"a wrong file in task {index + 1}, effect {at + 1}"] = changed
                changed = copy()
                del changed["operations"][index]["effects"]["declared"][at]
                out[f"a missing effect in task {index + 1}, effect {at + 1}"] = changed
    for index, operation in enumerate(request["operations"]):
        if operation["dependencies"]:
            changed = copy()
            changed["operations"][index]["dependencies"] = []
            out[f"a missing order in task {index + 1}"] = changed
    return out


def mix_faults(files: Sequence[dict], branches: Sequence[dict], total: int) -> list[str]:
    """The mix of section 7."""
    sizes = lambda group: sorted(len(case["expect"]["units"]) for case in group)  # noqa: E731
    pairs = lambda case: [pair["classification"] for pair in case["expect"]["pairs"]]  # noqa: E731
    kinds = [[{e["kind"] for e in unit["effects"]} for unit in case["expect"]["units"]] for case in files]
    order = lambda group: any(unit["dependsOn"] for case in group for unit in case["expect"]["units"])  # noqa: E731
    rules = (
        (total == 10 and sizes(files) == [2, 2, 3, 3, 3, 3, 3], "7 prompts about files, 2 with two tasks and 5 with three"),
        (sizes(branches) == [2, 2, 3], "3 prompts about branches, 2 with two tasks and 1 with three"),
        (sum(TOGETHER in pairs(case) for case in files) == 5, "exactly 5 of the 7 with a pair that can go on at the same time"),
        (any("conflicting" in pairs(case) for case in files), "a shared file"), (order(files), "an order between tasks about files"),
        (any(unit == {"read"} for case in kinds for unit in case), "a task that only reads"),
        (any(unit & {"delete", "deploy"} for case in kinds for unit in case), "a task that deletes or deploys"),
        (order(branches), "an order between branches"))
    return [f"the mix has not: {text}" for met, text in rules if not met]


def package_check(plugin: Path, package: Path, reader: Path, others: Mapping[str, str] | None = None, more: Sequence[Path] = ()) -> dict:
    """The six checks with the build at ``plugin``, and the comparison of the ``others``, the prompts of the trials and of the preflights.
    ``more``: files with earlier sets, besides those that the driver finds itself."""
    cases, earlier = json.loads(package.read_text(encoding="utf-8"))["cases"], earlier_sets(more=more)
    with tempfile.TemporaryDirectory(prefix="spec089-") as folder:
        client = BuildClient(plugin, Path(os.path.realpath(folder)) / "check")
        try:
            guidance = [path.read_text(encoding="utf-8") for path in sorted((client.plugin / "skills").rglob("*.md"))]
            if not guidance:
                refuse("build", "it has no packaged guidance")
            result = check_package(cases, json.loads(reader.read_text(encoding="utf-8")), client.attempt, repository=str(client.repository),
                                   guidance=guidance, tools=[text for tool in client.tools for text in strings(tool)], earlier=earlier)
        finally:
            client.close()
    compared = check_other_prompts(others or {}, cases, earlier.texts)
    return {**result, "passed": result["passed"] and all(row["passed"] for row in compared), "otherPrompts": compared, "earlierSets": earlier.files,
            "packageSha256": sha256_file(package), "readerSha256": sha256_file(reader), "scorerSha256": sha256_file(ROOT / SCORER),
            "pluginDigest": plugin_digest(plugin)}


# ----------------------------------------------------------------------------
# Making and comparing the frozen records
# ----------------------------------------------------------------------------
def freeze_record(driver: Driver, name: str, values: Mapping[str, Any], check: Mapping[str, Any] | None = None) -> dict:
    """A frozen record from the values that were decided. The driver adds every hash, and refuses a record that it would refuse later."""
    now = datetime.now(timezone.utc)
    data = {**json.loads(json.dumps(values)), "executionAuthorization": False, "date": now.date().isoformat()}
    if name == "freeze-1":
        data |= {"thresholds": dict(THRESHOLDS), "packageSha256": sha256_file(driver.package),
                 "files": {path: sha256_file(driver.records.root / path) for path in (*FROZEN_FILES, *values.get("files", []))}}
        plugins = values.get("plugins", {})
        if set(plugins) != set(HOSTS):
            refuse("frozen-hosts", "the path of the installed build for each host")
        data["plugins"] = {host: installed(host, driver.profile(host), path) for host, path in plugins.items()}
        driver.first, driver.candidate = Record(data, "", now), Record({"plugins": data["plugins"]}, "", now)
        for host, conf in data.get("hosts", {}).items():
            if set(conf) != HOST_KEYS - MADE_BY_THE_DRIVER:
                refuse("frozen-host", f"{host}: " + ", ".join(sorted(set(conf) ^ (HOST_KEYS - MADE_BY_THE_DRIVER))))
            if host not in driver.programs:
                refuse("host-program", host)
            conf["program"] = sha256_file(driver.programs[host])
            if missing := [path for path in conf["settings"] if not (driver.profile(host) / path).is_file()]:
                refuse("frozen-host", f"{host}: no file {', '.join(missing)}")
            conf["settings"] = {path: settings_digest(host, driver.profile(host), path) for path in conf["settings"]}
            file, *entry = SOURCE_ENTRY[host]
            conf["leftOut"] = {file: ".".join(entry)}
            if conf["checks"]:
                folder = driver.new_folder()
                try:
                    conf["checks"] = driver.surface(host, fixture.build(folder.repository), driver.keep / "surface")
                finally:
                    shutil.rmtree(folder.root, ignore_errors=True)
        check_first(data)
    elif name == "candidate":
        first = driver.records.load("freeze-1.json")
        if set(values.get("plugins", {})) != set(HOSTS):
            refuse("candidate-record", "one plugin directory for each host")
        plugins = {host: {**installed(host, driver.profile(host), path), "source": plugin_source(host, driver.profile(host))[1]} for host, path in values["plugins"].items()}
        if local := [host for host, plugin in plugins.items() if from_this_computer(host, plugin["source"])]:
            refuse("candidate-record", f"{', '.join(local)}: the plugin was installed from this computer, not from its public tag")
        for host, plugin in plugins.items():
            if others := other_builds(driver.profile(host), plugin["digest"]):
                refuse("plugin", f"{host}: another build of Agent Braid is still in its profile: {', '.join(others)}")
        wanted = {name: prompt_digest(first.data[key]) for name, key in (("trials", "trialPrompt"), ("preflights", "preflightPrompt"))}
        rows = check.get("otherPrompts", []) if check else []
        if len(rows) != 2 or {row.get("prompt"): row.get("sha256") for row in rows if row.get("passed") is True} != wanted:
            refuse("candidate-record", "the package check did not pass on the two prompts of the first freeze record")
        if not check or check.get("passed") is not True or check.get("packageSha256") != first.data["packageSha256"] or \
                {plugin["digest"] for plugin in plugins.values()} != {check.get("pluginDigest")}:
            refuse("candidate-record", "the package check did not pass on these plugins and this package")
        data |= {"freeze1Sha256": first.sha256, "packageCheckPassed": True, "plugins": plugins, "earlierSets": check.get("earlierSets", [])}
    else:
        driver.first, driver.candidate, _ = driver.records.freezes(False)
        if driver.records.cycle == 2:
            data["hosts"] = Records(driver.records.root, driver.records.ref, 1).freezes(True)[2].data["hosts"]
        data |= {"freeze1Sha256": driver.first.sha256, "candidateSha256": driver.candidate.sha256}
        check_second(data)
        driver.second = Record(data, "", now)
        if driver.records.cycle == 2:
            driver.records.same_as_the_first_cycle(driver.first.data, data)
        else:
            shown = trials_record(driver)["hosts"]
            for host in HOSTS:
                driver.route_shown(host)
                if (data["hosts"][host].get("unknownToolSeen") is True) != shown[host]["unknownToolSeen"]:
                    refuse("second-record", f"{host}: its trials say something else about a request for the unknown tool")
    return data


def compare_records(driver: Driver) -> list[dict]:
    """Every frozen item against what is there now, for the hosts whose program is given."""
    out = []
    for second in (False, True):
        try:
            driver.first, driver.candidate, driver.second = driver.records.freezes(second)
            out.append({"item": "the three records" if second else "the first record and the one of the candidate", "same": True})
        except Refusal as refused:
            out.append({"item": "the three records" if second else "the first record and the one of the candidate", "same": False, "cause": str(refused)})
            if not second:
                return out
    try:
        for _, detail, same in driver.compared(driver.programs):
            out.append({"item": detail, "same": same})
    except Refusal as refused:
        out.append({"item": "the installed plugins", "same": False, "cause": str(refused)})
    return out


# ----------------------------------------------------------------------------
# The command line
# ----------------------------------------------------------------------------
def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="The measurement of analyze-work on the three hosts (SPEC-089).")
    commands = parser.add_subparsers(dest="action", required=True)
    check = commands.add_parser("check-package", help="the six checks of the prompt package on a build; starts no host")
    check.add_argument("--plugin", type=Path, required=True, help="the root of the built or installed plugin")
    check.add_argument("--reader", type=Path, required=True, help="what the reader wrote from the prompts alone")
    digest = commands.add_parser("plugin-digest", help="the digest of an installed plugin, for the candidate record")
    digest.add_argument("--plugin", type=Path, required=True)
    check.add_argument("--trial-prompt", type=Path, help="the prompt of the route trials, when it exists")
    check.add_argument("--preflight-prompt", type=Path, help="the prompt of the preflights, when it exists")
    check.add_argument("--earlier", type=Path, action="append", default=[], metavar="FILE",
                       help="a file with one more earlier set, in any form of text; once for each file")
    freeze = commands.add_parser("freeze", help="make one of the frozen records from the decided values")
    freeze.add_argument("--record", choices=("freeze-1", "candidate", "freeze-2"), required=True)
    freeze.add_argument("--values", type=Path, required=True, help="JSON: what was decided, without the hashes")
    freeze.add_argument("--check", type=Path, help="for the candidate: what check-package wrote")
    compare = commands.add_parser("compare", help="the frozen records against what is there now")
    ready = commands.add_parser("ready", help="what a host must show before a session; starts none")
    ready.add_argument("--for", dest="covers", choices=("route-trials", "cycle"), required=True)
    trial = commands.add_parser("trial", help="one route trial of one host")
    trial.add_argument("--form", default="default")
    for sub in (ready, trial):
        sub.add_argument("--host", choices=HOSTS, required=True)
    trials = commands.add_parser("trials", help="write the record of all route trials, with the lists that they showed")
    cycle = commands.add_parser("cycle", help="the preflights and the measured sessions of a cycle")
    close = commands.add_parser("close-session", help="close a session that ended and that the driver cannot judge")
    close.add_argument("--session", type=int, required=True)
    close.add_argument("--code", required=True, help="the code of the error that the driver gave")
    runs = commands.add_parser("runs", help="write the run file of a cycle: numbers, states and causes")
    report = commands.add_parser("report", help="score and report a cycle that has ended")
    report.add_argument("--no-route", action="append", default=[], metavar="HOST=REASON", help="no cycle was started, because this host has no route")
    for sub in (freeze, compare, ready, trial, trials, cycle, close, runs, report):
        sub.add_argument("--place", type=Path, required=True, help="the directory with the profiles, outside the owner's home")
        sub.add_argument("--keep", type=Path, required=True, help="where the driver keeps its log and the streams")
        sub.add_argument("--ledger", type=Path, required=True)
        sub.add_argument("--node", help="the node that parses the scripts of Codex")
        for host in HOSTS:
            sub.add_argument(f"--{host}", type=Path, dest=f"program_{host}", help=f"the program of {host}")
    for sub in (check, freeze, compare, ready, trial, trials, cycle, close, runs, report):
        sub.add_argument("--package", type=Path, required=True, help="the prompts with their references")
    for sub in (freeze, compare, ready, cycle, close, runs, report):
        sub.add_argument("--number", type=int, choices=(1, 2), required=True, help="the cycle")
    for sub in (check, freeze, trials, runs, report):
        sub.add_argument("--output", type=Path, required=True)
    return parser.parse_args(argv)


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        value = None
    return value if isinstance(value, dict) else refuse("input-unreadable", path.name)


def execute(args: argparse.Namespace) -> dict:
    """Does one command. What it returns is what the operator sees: numbers, states and causes."""
    now = datetime.now(timezone.utc)
    if args.action == "plugin-digest":
        return {"digest": plugin_digest(args.plugin)}
    if args.action == "check-package":
        others = {name: path.read_text(encoding="utf-8") for name, path in (("trials", args.trial_prompt), ("preflights", args.preflight_prompt)) if path}
        out = package_check(args.plugin, args.package, args.reader, others, args.earlier)
        write_new(args.output, out)
        return {"passed": out["passed"], "faults": [fault for check in out["checks"] for fault in check["faults"]],
                "otherPrompts": {row["prompt"]: row["passed"] for row in out["otherPrompts"]}, "earlierSets": len(out["earlierSets"])}
    check_place(args.place, real_home())
    programs = {host: path for host in HOSTS if (path := getattr(args, f"program_{host}"))}
    driver = Driver(args.place, args.keep, Ledger(args.ledger), Records(ROOT, cycle=getattr(args, "number", 1)), programs, args.package, args.node)
    if args.action == "freeze":
        out = freeze_record(driver, args.record, read_json(args.values), read_json(args.check) if args.check else None)
        write_new(args.output, out)
        return {"record": args.record, "date": out["date"], "sha256": sha256_file(args.output)}
    if args.action == "compare":
        items = compare_records(driver)
        return {"same": all(item["same"] for item in items), "items": items}
    if args.action == "ready":
        points = driver.ready(args.host, args.covers, now)
        return {"host": args.host, "ready": all(point["passed"] for point in points), "points": points}
    if args.action == "trial":
        row = driver.trial(args.host, now, args.form)
        return {key: row.get(key) for key in ("n", "host", "form", "state", "causes", "passed", "record")} | (
            {"nextForm": driver.claude_form()} if args.host == "claude-code" else {})
    if args.action == "trials":
        driver.load(second=False)
        out = trials_record(driver)
        write_new(args.output, out)
        return {"trials": len(out["trials"]), "hosts": {host: {key: row[key] for key in ("trials", "passed")} for host, row in out["hosts"].items()},
                "claudeCodeForm": out["hosts"]["claude-code"]["form"]}
    if args.action == "cycle":
        return {"ended": driver.run_cycle(lambda: datetime.now(timezone.utc))}
    if args.action == "close-session":
        row = driver.close_session(args.session, args.code)
        return {key: row.get(key) for key in ("n", "host", "kind", "state", "code")}
    if args.action == "runs":
        driver.load(second=True)
        out = runs_record(driver)
        write_new(args.output, out)
        return {"sessions": len(out["sessions"]), "ended": out["ended"]}
    if args.no_route:
        out = not_started_report(driver, dict(item.partition("=")[::2] for item in args.no_route))
        write_new(args.output, out)
        return {"overall": "not-started", "unobserved": sorted(item.partition("=")[0] for item in args.no_route)}
    out = build_report(driver)
    write_new(args.output, out)
    return {"overall": out["verdict"]["overall"], "endedEarly": out["endedEarly"]}


def write_new(path: Path, value: Any) -> None:
    with open(path, "x", encoding="utf-8") as file:
        file.write(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    try:
        print(json.dumps(execute(parse_args(sys.argv[1:] if argv is None else argv)) | {"executionAuthorization": False}, indent=1))
        return 0
    except (Refusal, LedgerRefusal) as refused:
        print(json.dumps({"refused": refused.code, "detail": refused.detail}), file=sys.stderr)
        return 97


if __name__ == "__main__":
    sys.exit(main())
