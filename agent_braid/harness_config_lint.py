# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 G7 agent-config security lint and hook fingerprint (offline, read-only).

``lint_paths`` reads only the files its caller names, relative to a caller-given root,
and reports pattern findings by rule, path and line. It follows no symlink (every path
component is checked with ``lstat`` and the file is opened with ``O_NOFOLLOW``), reads
at most 1 MiB + 1 bytes of at most 256 files, and uses only regular expressions without
nested quantifiers. A ``secret-like`` finding records only the match length; no finding
contains the matched text. A pattern lint has false positives and false negatives: a
clean result is not a security guarantee.

``hook_fingerprint`` hashes the sorted ``(event, matcher, sha256(command))`` triples of a
hooks file. The caller folds it into the ``toolSetSha256`` identity with ``fold_tool_set``,
so ``harness_lifecycle.check_drift`` reports a changed hook as ``stale-tool`` with no
change to ``harness_promotion.IDENTITY``. Nothing here runs a hook, reads a host setting,
opens a network connection or authorizes anything: ``executionAuthorization`` is false.

Rule ideas adapted from everything-claude-code's config-health (MIT); no code is copied.
"""
from __future__ import annotations

from collections.abc import Sequence
from hashlib import sha256
import json
import os
from pathlib import PurePosixPath
import re
import shlex
import stat
from typing import Any

LINT_FORMAT = "braid-harness-config-lint/v0.1"
MAX_FILES = 256
MAX_BYTES = 1 << 20
MAX_FINDINGS = 4096
RULES = ("broad-allow", "bypass-permissions", "injection-phrase", "secret-like",
         "hook-unpinned-command")
_FOLD_DOMAIN = b"braid-spec092-hook-fold/v0.1"
_HASH = re.compile(r"[0-9a-f]{64}\Z")

_BROAD_BASH = re.compile(r"Bash\(\s*\*{1,2}\s*\)")
_ALLOW_OPEN = re.compile(r"\"allow\"\s*:\s*\[")
_STAR_ENTRY = re.compile(r"\"\*\"")
_BYPASS = re.compile(r"bypassPermissions|--dangerously-skip-permissions|dangerouslyDisableSandbox")
_INJECTION = re.compile(
    r"ignore\s+(?:all\s+)?(?:the\s+)?previous\s+instructions"
    r"|disregard\s+(?:all\s+)?(?:the\s+)?(?:previous\s+instructions|system\s+prompt)"
    r"|forget\s+your\s+instructions"
    r"|reveal\s+your\s+system\s+prompt"
    r"|you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE)
_SECRETS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}"),
    re.compile(r"\bxox[bp]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
_COMMAND = re.compile(r"\"command\"\s*:\s*\"((?:[^\"\\]|\\.)*)\"")
_CURL_PINNED = re.compile(r"[/@=]v?\d+\.\d+|[0-9a-f]{40}")
_WRAPPERS = frozenset({"env", "exec", "sudo", "command", "time", "nohup"})
_FLOATING =frozenset({"latest", "next", "canary"})


class ConfigLintError(ValueError):
    """A refused input with a fixed reason code."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ConfigLintError(reason)


# --- reading ------------------------------------------------------------------------


def _relative(path: Any) -> tuple[str, ...]:
    _require(type(path) is str and path != "" and "\x00" not in path and "\\" not in path,
             "invalid-path")
    pure = PurePosixPath(path)
    _require(not pure.is_absolute() and ".." not in pure.parts and "." not in path.split("/")
             and pure.parts != (), "invalid-path")
    return pure.parts


def _read(root: str, path: str) -> bytes:
    parts = _relative(path)
    current = root
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        try:
            mode = os.lstat(current).st_mode
        except OSError:
            raise ConfigLintError("unreadable") from None
        _require(not stat.S_ISLNK(mode), "symlink")
        _require(stat.S_ISREG(mode) if index == len(parts) - 1 else stat.S_ISDIR(mode), "not-regular")
    try:
        size = os.lstat(current).st_size
        _require(size <= MAX_BYTES, "input-too-large")
        fd = os.open(current, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError:
        raise ConfigLintError("unreadable") from None
    _require(len(data) <= MAX_BYTES, "input-too-large")
    return data


# --- rules --------------------------------------------------------------------------


def _finding(rule: str, path: str, line: int, match: str, *, length_only: bool = False,
             bare: bool = False) -> dict:
    """``bare`` records neither hash nor length (a hook command may embed a secret)."""
    out: dict[str, Any] = {"rule": rule, "path": path, "line": line}
    if length_only:
        out["length"] = len(match)
    elif not bare:
        out["matchSha256"] = sha256(match.encode("utf-8")).hexdigest()
    return out


def _unpinned(command: str) -> bool:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        words = command.split()
    starts = True
    for index, word in enumerate(words):
        if word and set(word) <= set(";&|()"):
            starts = True
            continue
        at_start, starts = starts, False
        if at_start and (word in _WRAPPERS or ("=" in word and not word.startswith("-"))):
            starts = True
            continue
        if not at_start:
            continue
        tool = os.path.basename(word)
        rest = words[index + 1:]
        if tool == "curl":
            if not any(_CURL_PINNED.search(w) for w in rest if "://" in w):
                return True
        elif tool in ("npx", "uvx"):
            package = _package(rest)
            if package is None or not _pinned(package):
                return True
    return False


def _package(rest: list[str]) -> str | None:
    take_next = False
    for word in rest:
        if take_next:
            return word
        if word in ("--from", "--package", "-p"):
            take_next = True
        elif not word.startswith("-"):
            return word
    return None


def _pinned(package: str) -> bool:
    if "==" in package:
        return True
    at = package.rfind("@")
    return at > 0 and package[at + 1:] not in _FLOATING and package[at + 1:] != ""


def _scan(path: str, text: str) -> list[dict]:
    findings: list[dict] = []
    in_allow = False
    for number, line in enumerate(text.split("\n"), start=1):
        for match in _BROAD_BASH.finditer(line):
            findings.append(_finding("broad-allow", path, number, match.group()))
        tail = line
        if not in_allow:
            opened = _ALLOW_OPEN.search(line)
            if opened:
                in_allow, tail = True, line[opened.end():]
        if in_allow:
            closed = tail.find("]")
            body = tail if closed < 0 else tail[:closed]
            for match in _STAR_ENTRY.finditer(body):
                findings.append(_finding("broad-allow", path, number, match.group()))
            if closed >= 0:
                in_allow = False
        for match in _BYPASS.finditer(line):
            findings.append(_finding("bypass-permissions", path, number, match.group()))
        for match in _INJECTION.finditer(line):
            findings.append(_finding("injection-phrase", path, number, " ".join(match.group().lower().split())))
        for pattern in _SECRETS:
            for match in pattern.finditer(line):
                findings.append(_finding("secret-like", path, number, match.group(), length_only=True))
        for match in _COMMAND.finditer(line):
            try:
                command = json.loads(f'"{match.group(1)}"')
            except ValueError:
                continue
            if _unpinned(command):
                findings.append(_finding("hook-unpinned-command", path, number, command, bare=True))
    return findings


def lint_paths(root: str, paths: Sequence[str]) -> dict:
    """Lint at most 256 files given relative to ``root``; refuse symlinks and oversize input."""
    _require(type(root) is str and root != "", "invalid-root")
    _require(isinstance(paths, Sequence) and not isinstance(paths, (str, bytes)), "invalid-path")
    _require(len(paths) <= MAX_FILES, "too-many-files")
    findings: list[dict] = []
    for path in paths:
        data = _read(root, path)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ConfigLintError("invalid-encoding") from None
        findings.extend(_scan(path, text))
    truncated = len(findings) > MAX_FINDINGS
    result = {"format": LINT_FORMAT, "files": len(paths), "findings": findings[:MAX_FINDINGS],
              "clean": not findings, "executionAuthorization": False}
    if truncated:
        result["truncated"] = True
    return result


# --- hook fingerprint ---------------------------------------------------------------


def hook_fingerprint(hooks_json_bytes: bytes) -> str:
    """SHA-256 over the sorted (event, matcher, sha256(command)) triples of a hooks file."""
    _require(type(hooks_json_bytes) is bytes and len(hooks_json_bytes) <= MAX_BYTES, "input-too-large")
    try:
        document = json.loads(hooks_json_bytes.decode("utf-8"))
    except ValueError:
        raise ConfigLintError("invalid-hooks") from None
    hooks = document.get("hooks") if isinstance(document, dict) else None
    _require(isinstance(hooks, dict), "invalid-hooks")
    triples: list[list[str]] = []
    for event, groups in hooks.items():
        _require(isinstance(groups, list), "invalid-hooks")
        for group in groups:
            _require(isinstance(group, dict) and isinstance(group.get("hooks"), list), "invalid-hooks")
            matcher = group.get("matcher", "")
            _require(isinstance(matcher, str), "invalid-hooks")
            for hook in group["hooks"]:
                _require(isinstance(hook, dict), "invalid-hooks")
                command = hook.get("command")
                if not isinstance(command, str):
                    command = json.dumps(hook, sort_keys=True, separators=(",", ":"))
                triples.append([event, matcher, sha256(command.encode("utf-8")).hexdigest()])
    triples.sort()
    return sha256(json.dumps(triples, separators=(",", ":")).encode("utf-8")).hexdigest()


def fold_tool_set(tool_set_sha256: str, fingerprint: str) -> str:
    """The value a caller passes as ``toolSetSha256`` so a changed hook shows as ``stale-tool``."""
    _require(type(tool_set_sha256) is str and _HASH.fullmatch(tool_set_sha256) is not None
             and type(fingerprint) is str and _HASH.fullmatch(fingerprint) is not None, "invalid-hash")
    return sha256(_FOLD_DOMAIN + b"\x00" + tool_set_sha256.encode() + b"\x00"
                  + fingerprint.encode()).hexdigest()
