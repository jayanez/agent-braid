# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 guard policies G1 to G4 over modeled hook events (offline, advisory).

Four pure policies (``braid-harness-guard/v0.1``): ``integrity_guard`` (G1),
``hidden_unicode`` (G2), ``FactGate`` (G3) and ``stop_check`` (G4), plus the C6
adapter ``to_hook_result``. They read no file, clock, host, model or network and start
no process. Every result is one canonical-JSON-serializable dict with a fixed reason
code and ``executionAuthorization`` false. No finding carries matched text.

The guards are heuristic and advisory, not a security boundary: Bash write forms
outside the contract (heredocs, ``python -c``, ``bash -c``, ``dd``, ``install``,
``git apply``), shell variables and absolute paths are not detected, and the protected
path lists are module constants awaiting a reviewed change. Registered as a C6 hook
entry through ``harness_hooks`` a guard stays ``blocked`` under
``harness_components.derive_admission``; nothing here activates or wires a native hook.

Design ideas only (no code copied) come from the MIT-licensed config-protection,
block-no-verify and gateguard hooks of affaan-m/ECC and the guard-bash and
scrub-unicode hooks of Gn0m0-dei/the-forgerdr; see ``docs/development/THIRD_PARTY.md``.
"""
from __future__ import annotations

from hashlib import sha256
import posixpath
import re
import shlex
from typing import Any

FORMAT = "braid-harness-guard/v0.1"
MAX_TEXT_BYTES = 1 << 20
MAX_FINDINGS = 4096
MAX_TARGETS = 4096
MAX_FACT_CHARS = 500
MAX_TURNS = 4096
MAX_TURN_ID = 128

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
TOOLS = EDIT_TOOLS + ("Bash",)

CONFIG_PATTERNS = (
    "pyproject.toml", "setup.cfg", "setup.py", "tox.ini", ".flake8", "ruff.toml",
    ".ruff.toml", "mypy.ini", ".pylintrc", ".pre-commit-config.yaml", ".editorconfig",
    "**/conftest.py", ".github/workflows/**", ".spectorque.json", ".mcp.json")
PROTECTED = (
    ("protected-config", CONFIG_PATTERNS),
    ("protected-verifier", ("scripts/validate_*.py", "scripts/check_*.py",
                            "scripts/har_task_qa.py", "scripts/har_pointer_check.py")),
    ("protected-corpus", ("corpus/**", "tests/fixtures/**", "specs/*/evidence/**")),
    ("protected-baseline", ("specs/*/assurance.json", "**/baseline*.json",
                            "**/*.baseline.json")),
)
TEST_PATTERNS = ("tests/**", "**/test_*.py")
DOCS_PATTERNS = ("**/*.md", "docs/**")
REQUIRED_FACTS = {
    "source": ("callers", "affected_api", "user_instruction"),
    "test": ("behavior_under_test", "user_instruction"),
    "config": ("reason", "user_instruction"),
    "docs": ("user_instruction",),
}

ALTERNATIVES = {
    "protected-config": "Do not edit tool or project configuration to make a check pass; "
                        "change the code under test or ask the owner to approve the change.",
    "protected-verifier": "Do not edit a verifier script; fix the code it checks or ask "
                          "the owner to change the verifier.",
    "protected-corpus": "Do not edit evidence, corpus or fixtures to match a result; "
                        "record the result as obtained or ask the owner to approve the change.",
    "protected-baseline": "Do not rewrite an assurance or baseline file to absorb a change; "
                          "ask the owner to approve a baseline update.",
    "path-escape": "Use a path relative to the workspace root that stays inside it.",
    "no-verify": "Run the hooks and fix what they report instead of skipping them.",
    "force-push": "Push without force; ask the owner to resolve a divergence.",
    "hard-reset": "Keep local work: commit it to a branch, or ask the owner before "
                  "discarding it.",
    "broad-kill": "Stop only the process you started, by its process id.",
    "invalid-event": "Send an event of the documented shape.",
    "facts-required": "State the required facts for this target, then retry the mutation.",
    "target-budget-exceeded": "Start a new session; this gate reached its target limit.",
    "chat-question": "End with what was done and what you need from the owner, "
                     "not with a question in chat.",
    "missing-report": "Add a line starting with Report, or a '## Report' heading, that "
                      "states what was done.",
    "missing-evidence": "Cite the evidence file path (evidence/...) that backs the claims.",
}


def _record(guard: str, decision: str, reason: str, **extra: Any) -> dict:
    return {"format": FORMAT, "guard": guard, "decision": decision, "reason": reason,
            "alternative": ALTERNATIVES.get(reason) if decision == "deny" else None,
            **extra, "executionAuthorization": False}


# --- path handling ---------------------------------------------------------

def _glob(pattern: str) -> re.Pattern:
    """Translate a path pattern: ``**/`` any depth, ``**`` anything, ``*`` within a segment."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


_PROTECTED = tuple((reason, tuple(_glob(p) for p in patterns)) for reason, patterns in PROTECTED)
_CONFIG = _PROTECTED[0][1]
_TEST = tuple(_glob(p) for p in TEST_PATTERNS)
_DOCS = tuple(_glob(p) for p in DOCS_PATTERNS)


class _Refuse(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _normalize(path: Any) -> str:
    """Normalize a workspace-relative POSIX path or refuse (``path-escape``/``invalid-event``)."""
    if type(path) is not str or not path or "\x00" in path:
        raise _Refuse("invalid-event")
    value = path.replace("\\", "/")
    if value.startswith("/") or re.match(r"[A-Za-z]:", value):
        raise _Refuse("path-escape")
    value = posixpath.normpath(value)
    if value == ".":
        raise _Refuse("invalid-event")
    if value == ".." or value.startswith("../"):
        raise _Refuse("path-escape")
    return value


def _matches(path: str, patterns: tuple) -> bool:
    return any(p.fullmatch(path) for p in patterns)


def _protected_reason(path: str) -> str | None:
    for reason, patterns in _PROTECTED:
        if _matches(path, patterns):
            return reason
    return None


# --- G1 command parsing ------------------------------------------------------

_OPERATORS = re.compile(r"&&|\|\||>>|>\||&>>|&>|>&|[;|&<>()]")
_PUNCT = set("();<>|&")
_SEPARATORS = {";", "&&", "||", "|", "&", "(", ")"}
_REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&"}
_WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "builtin"}
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def _newlines_to_separators(command: str) -> str:
    out, quote, escaped = [], "", False
    for ch in command:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            ch = " ; "
        out.append(ch)
    return "".join(out)


def _segments(command: str) -> list[tuple[list[str], list[str]]]:
    """Split a command into ``(words, redirect_targets)`` per simple command."""
    lex = shlex.shlex(_newlines_to_separators(command), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    tokens: list[str] = []
    for token in lex:
        if token and all(c in _PUNCT for c in token):
            tokens.extend(_OPERATORS.findall(token))
        else:
            tokens.append(token)
    segments: list[tuple[list[str], list[str]]] = []
    words: list[str] = []
    targets: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token in _SEPARATORS:
            segments.append((words, targets))
            words, targets = [], []
        elif token in _REDIRECTS and i + 1 < len(tokens) and tokens[i + 1] not in _SEPARATORS \
                and tokens[i + 1] not in _REDIRECTS and tokens[i + 1] != "<":
            operand = tokens[i + 1]
            if not (token == ">&" and (operand.isdigit() or operand == "-")):
                targets.append(operand)
            i += 1
        elif token != "<":
            words.append(token)
        i += 1
    segments.append((words, targets))
    return [s for s in segments if s[0] or s[1]]


def _command_word(words: list[str]) -> int:
    i = 0
    while i < len(words):
        word = words[i]
        if _ASSIGN.match(word):
            i += 1
        elif posixpath.basename(word) in _WRAPPERS:
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 1
        else:
            break
    return i


def _short_has(arg: str, letter: str) -> bool:
    return arg.startswith("-") and not arg.startswith("--") and letter in arg[1:]


def _git_reason(args: list[str]) -> str | None:
    if "--no-verify" in args:
        return "no-verify"
    j = 0
    while j < len(args) and args[j].startswith("-"):
        j += 2 if args[j] in ("-C", "-c") else 1
    if j >= len(args):
        return None
    sub, rest = args[j], args[j + 1:]
    if sub == "push":
        for arg in rest:
            if arg.startswith("--force") or _short_has(arg, "f") or \
                    (not arg.startswith("-") and arg.startswith("+")):
                return "force-push"
    elif sub == "reset":
        if "--hard" in rest:
            return "hard-reset"
    elif sub == "checkout":
        if any(a == "--force" or _short_has(a, "f") for a in rest):
            return "hard-reset"
    elif sub == "clean":
        if any(a == "--force" or _short_has(a, "f") for a in rest):
            return "hard-reset"
    return None


def _kill_reason(name: str, args: list[str]) -> str | None:
    if name in ("pkill", "killall"):
        return "broad-kill"
    if name == "kill" and "-1" in args:
        signal = any(a in ("-9", "-KILL", "-SIGKILL") for a in args) or any(
            a == "-s" and i + 1 < len(args) and args[i + 1] in ("9", "KILL", "SIGKILL")
            for i, a in enumerate(args))
        return "broad-kill" if signal else None
    return None


def _operands(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-")]


def _sed_targets(args: list[str]) -> list[str]:
    in_place = any(a == "--in-place" or a.startswith("--in-place=") or _short_has(a, "i")
                   for a in args)
    if not in_place:
        return []
    files, scripted, i = [], False, 0
    while i < len(args):
        arg = args[i]
        if arg in ("-e", "-f", "--expression", "--file"):
            scripted = True
            i += 2
            continue
        if arg.startswith(("--expression=", "--file=")):
            scripted = True
        elif not arg.startswith("-"):
            files.append(arg)
        i += 1
    return files if scripted else files[1:]


def _write_targets(name: str, args: list[str]) -> list[str]:
    if name == "tee":
        return _operands(args)
    if name == "sed":
        return _sed_targets(args)
    if name in ("cp", "mv"):
        return _operands(args)[-1:]
    if name == "rm":
        return _operands(args)
    return []


def _bash_reason(command: str) -> str | None:
    try:
        segments = _segments(command)
    except ValueError:
        raise _Refuse("invalid-event") from None
    for words, redirects in segments:
        targets = list(redirects)
        i = _command_word(words)
        if i < len(words):
            name, args = posixpath.basename(words[i]), words[i + 1:]
            reason = _git_reason(args) if name == "git" else _kill_reason(name, args)
            if reason:
                return reason
            targets.extend(_write_targets(name, args))
        for target in targets:
            if target.startswith("/"):
                continue  # absolute targets cannot be mapped onto the workspace (limit)
            reason = _protected_reason(_normalize(target))
            if reason:
                return reason
    return None


def integrity_guard(event: Any) -> dict:
    """G1: deny writes to protected paths and destructive or check-bypassing commands."""
    try:
        if type(event) is not dict or type(event.get("tool")) is not str or event["tool"] not in TOOLS:
            raise _Refuse("invalid-event")
        if event["tool"] == "Bash":
            if type(event.get("command")) is not str:
                raise _Refuse("invalid-event")
            reason = _bash_reason(event["command"])
        else:
            reason = _protected_reason(_normalize(event.get("path")))
    except _Refuse as refusal:
        return _record("integrity_guard", "deny", refusal.reason)
    if reason:
        return _record("integrity_guard", "deny", reason)
    return _record("integrity_guard", "allow", "ok")


# --- G2 hidden Unicode ---------------------------------------------------------

_ZERO_WIDTH = {0x200B, 0x2060, 0x180E}
_ADVISORY = {0x200C, 0x200D, 0x200E, 0x200F, 0x061C}
_BOM = 0xFEFF


def _hidden_class(code: int, index: int) -> str | None:
    if code in _ZERO_WIDTH or (code == _BOM and index != 0):
        return "zero-width"
    if 0x202A <= code <= 0x202E or 0x2066 <= code <= 0x2069:
        return "bidi-control"
    if 0xE0000 <= code <= 0xE007F:
        return "tag"
    if code in _ADVISORY or code == _BOM:
        return "advisory"
    return None


def hidden_unicode(text: Any, *, return_text: bool = False) -> dict:
    """G2: report invisible and bidi-control code points; optionally return scrubbed text."""
    base = {"format": FORMAT, "guard": "hidden_unicode", "executionAuthorization": False}
    if type(text) is not str:
        return {**base, "outcome": "refused", "reason": "invalid-input"}
    if len(text.encode("utf-8", "surrogatepass")) > MAX_TEXT_BYTES:
        return {**base, "outcome": "refused", "reason": "input-too-large"}
    findings, kept, clean, truncated = [], [], True, False
    for index, char in enumerate(text):
        klass = _hidden_class(ord(char), index)
        if klass is None or klass == "advisory":
            kept.append(char)
        else:
            clean = False
        if klass is not None:
            if len(findings) < MAX_FINDINGS:
                findings.append({"class": klass, "codepoint": f"U+{ord(char):04X}",
                                 "index": index})
            else:
                truncated = True
    scrubbed = "".join(kept)
    result = {**base, "outcome": "checked", "reason": None, "clean": clean,
              "findings": findings, "truncated": truncated,
              "scrubbedSha256": sha256(scrubbed.encode("utf-8", "surrogatepass")).hexdigest()}
    if return_text:
        result["scrubbedText"] = scrubbed
    return result


# --- G3 fact-forcing gate -------------------------------------------------------

def target_class(path: str) -> str:
    """Class of a normalized target: test, config, docs or source (in that order)."""
    if _matches(path, _TEST):
        return "test"
    if _matches(path, _CONFIG):
        return "config"
    if _matches(path, _DOCS):
        return "docs"
    return "source"


def _supported(facts: Any, keys: tuple[str, ...]) -> list[str]:
    """Return the required keys that are missing, empty or over the length bound."""
    if type(facts) is not dict:
        return list(keys)
    return [k for k in keys if type(facts.get(k)) is not str or not facts[k].strip()
            or len(facts[k]) > MAX_FACT_CHARS]


class FactGate:
    """G3: deny the first mutation of each target in a session until facts are stated."""

    def __init__(self) -> None:
        self._admitted: set[str] = set()
        self._exhausted = False

    @property
    def admitted(self) -> int:
        return len(self._admitted)

    def decide(self, event: Any) -> dict:
        guard = "fact_gate"
        try:
            if type(event) is not dict or type(event.get("tool")) is not str:
                raise _Refuse("invalid-event")
            if event["tool"] not in EDIT_TOOLS:
                return _record(guard, "allow", "not-a-mutation")
            target = _normalize(event.get("path"))
        except _Refuse as refusal:
            return _record(guard, "deny", refusal.reason)
        klass = target_class(target)
        if self._exhausted:
            return _record(guard, "deny", "target-budget-exceeded", targetClass=klass)
        if target in self._admitted:
            return _record(guard, "allow", "ok", targetClass=klass)
        if len(self._admitted) >= MAX_TARGETS:
            self._exhausted = True
            return _record(guard, "deny", "target-budget-exceeded", targetClass=klass)
        missing = _supported(event.get("facts"), REQUIRED_FACTS[klass])
        if missing:
            return _record(guard, "deny", "facts-required", targetClass=klass,
                           missing=missing)
        self._admitted.add(target)
        return _record(guard, "allow", "ok", targetClass=klass)


# --- G4 stop-turn check -----------------------------------------------------------

_FENCE = re.compile(r"\s*(```|~~~)")
_EVIDENCE = re.compile(r"evidence/[^\s`'\")\]]")


class StopState:
    """Caller-held record of the turn ids already denied (bounded by ``MAX_TURNS``)."""

    def __init__(self) -> None:
        self._denied: set[str] = set()

    @property
    def size(self) -> int:
        return len(self._denied)

    def has_denied(self, turn_id: str) -> bool:
        return turn_id in self._denied


def _outside_fences(text: str) -> list[str]:
    lines, fenced = [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            lines.append(line)
    return lines


def stop_check(turn: Any, state: StopState) -> dict:
    """G4: deny a final turn once per ``turn_id`` for form defects; never loop."""
    guard = "stop_check"
    if type(state) is not StopState:
        return _record(guard, "deny", "invalid-event")
    valid = (type(turn) is dict and type(turn.get("turn_id")) is str
             and 0 < len(turn["turn_id"]) <= MAX_TURN_ID and type(turn.get("text")) is str
             and len(turn["text"].encode("utf-8", "surrogatepass")) <= MAX_TEXT_BYTES
             and all(type(turn.get(k)) is bool for k in
                     ("stop_hook_active", "require_report", "require_evidence")))
    if not valid:
        return _record(guard, "deny", "invalid-event")
    if turn["stop_hook_active"]:
        return _record(guard, "allow", "stop-hook-active")
    if state.has_denied(turn["turn_id"]):
        return _record(guard, "allow", "already-denied")
    lines = _outside_fences(turn["text"])
    nonblank = [line.rstrip() for line in lines if line.strip()]
    reason = None
    if nonblank and nonblank[-1].endswith("?"):
        reason = "chat-question"
    elif turn["require_report"] and not any(
            line.startswith("Report") or line.startswith("## Report") for line in lines):
        reason = "missing-report"
    elif turn["require_evidence"] and not _EVIDENCE.search(turn["text"]):
        reason = "missing-evidence"
    if reason is None:
        return _record(guard, "allow", "ok")
    if state.size >= MAX_TURNS:
        return _record(guard, "allow", "state-budget-exceeded")
    state._denied.add(turn["turn_id"])
    return _record(guard, "deny", reason)


# --- C6 adapter ---------------------------------------------------------------------

def to_hook_result(record: Any) -> dict:
    """Adapt a guard record to the ``{decision, note}`` result ``harness_hooks`` accepts."""
    if (type(record) is dict and type(record.get("decision")) is str and record["decision"] in ("allow", "deny")
            and type(record.get("reason")) is str and 0 < len(record["reason"]) <= 64
            and record.get("executionAuthorization") is False):
        return {"decision": record["decision"], "note": record["reason"]}
    return {"decision": "deny", "note": "invalid-record"}
