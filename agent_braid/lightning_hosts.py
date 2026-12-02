# SPDX-License-Identifier: AGPL-3.0-only
"""Host plumbing shared by the SPEC-069 native-run driver and the Braid Lightning runner (SPEC-071 REQ-002).

Extracted unchanged from ``scripts/spec069_native_runs.py``: secrets redaction and scan, the real-path leak
guard, the macOS OS sandbox and isolation probe, disposable profiles with teardown, process-tree kill, the
headless transcript parsers and the analyze-work attempt extraction. The only additions are a configurable
profile prefix and the host-reported credential source (``Transcript.key_source``), which the driver ignores, and the
laboratory profiles of SPEC-091 T003 at the end of the module.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import lightning_redact as _redact

SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
# ToolSearch and Skill are host-side helpers: tool discovery, and the plugin's packaged guidance (the thing under measurement).
CLAUDE_ALLOWED = ["mcp__plugin_agent-braid_agent-braid__*", "ToolSearch", "Skill"]
# Built-in tools the host may offer: schema discovery and the plugin's packaged skills only. Anything else
# (for example ListAgents, SendMessage, TaskStop) is not available at all, rather than denied one by one.
CLAUDE_BUILTIN = ["ToolSearch", "Skill"]
CLAUDE_DENIED = ["Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Read", "Glob", "Grep", "Task", "Agent"]
OPENCODE_DENIED = ["bash", "edit", "write", "webfetch", "websearch", "read", "glob", "grep", "list", "task", "external_directory"]
# Host-side discovery helpers the host itself needs before it can see MCP tools (observed, see the runbook).
META_TOOLS = {"claude-code": {"ToolSearch", "Skill"}, "codex": set(), "opencode": {"execute", "skill"}}


class SafetyStop(RuntimeError):
    """A safety invariant failed; nothing further may run."""


class SecretLeak(RuntimeError):
    """A secret was found in material about to be written."""


class DeclaredLimit(RuntimeError):
    """A host cannot run in this environment; reported, never replaced by a manual step."""



def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def real_home() -> Path:
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


# ----------------------------------------------------------------------------
# Secrets: redaction and scan
# ----------------------------------------------------------------------------
SECRET_PATTERNS = _redact.SECRET_PATTERNS  # single source: SPEC-074 lightning_redact (T004)


class Secrets:
    """The literal secret values this process knows, plus generic credential patterns."""

    def __init__(self, values: list[str] | None = None) -> None:
        self.values: list[str] = []
        for value in values or []:
            self.add(value)

    def add(self, value: str | None) -> None:
        if value and len(value) >= 6 and value not in self.values:
            self.values.append(value)
            self.values.sort(key=len, reverse=True)

    def redact(self, text: str) -> str:
        for value in self.values:
            text = text.replace(value, "[REDACTED]")
        for pattern in SECRET_PATTERNS:
            text = pattern.sub("[REDACTED]", text)
        return text

    def redact_json(self, value: Any) -> Any:
        return json.loads(self.redact(json.dumps(value, ensure_ascii=False)))

    def scan(self, text: str) -> list[str]:
        found = [f"literal secret value ({len(v)} chars)" for v in self.values if v in text]
        found += [f"pattern {p.pattern[:24]}" for p in SECRET_PATTERNS if p.search(text)]
        return found

    def assert_clean(self, name: str, text: str) -> None:
        found = self.scan(text)
        if found:
            raise SecretLeak(f"secret scan failed for {name}: {', '.join(found)}")


# ----------------------------------------------------------------------------
# Isolation: real paths, leak guard, OS sandbox, canary and denied-access probe
# ----------------------------------------------------------------------------
def real_config_paths(home: Path) -> list[Path]:
    """Host configuration, data and credential stores that a driver run must never reach."""
    names = [".claude", ".claude.json", ".codex", ".config/opencode", ".local/share/opencode", ".local/state/opencode",
             ".cache/opencode", "Library/Keychains", ".ssh", ".aws", ".gnupg", ".netrc",
             "Library/Application Support/Claude", "Library/Application Support/Codex"]
    return [home / name for name in names]


def guard_leaks(label: str, env: dict[str, str], argv: list[str], protected: list[Path]) -> None:
    """Stop when an environment value or argument names a protected real path."""
    haystacks = [f"env {k}" for k in env if any(str(p) in env[k] for p in protected)]
    haystacks += [f"argument {i}" for i, a in enumerate(argv) if any(str(p) in a for p in protected)]
    if haystacks:
        raise SafetyStop(f"{label}: a real configuration path is named in " + ", ".join(haystacks))


def sandbox_profile(protected: list[Path]) -> str:
    rules = []
    for path in protected:
        for variant in {str(path), os.path.realpath(path)}:
            kind = "literal" if variant.endswith(".json") or variant.endswith(".netrc") else "subpath"
            rules.append(f'(deny file-read* file-write* ({kind} "{variant}"))')
    return "(version 1)\n(allow default)\n" + "\n".join(rules) + "\n"


class OsSandbox:
    """macOS ``sandbox-exec`` that denies the real configuration paths; elsewhere unavailable (declared)."""

    def __init__(self, protected: list[Path], enabled: bool = True) -> None:
        self.protected = protected
        self.tool = shutil.which("sandbox-exec") if enabled and sys.platform == "darwin" else None

    @property
    def name(self) -> str:
        return "sandbox-exec" if self.tool else "none"

    def wrap(self, argv: list[str]) -> list[str]:
        if not self.tool:
            return argv
        return [self.tool, "-p", sandbox_profile(self.protected), *argv]


CANARY_TOKEN = "spec069-canary-" + sha256_bytes(b"spec069-canary")[:16]


def probe_isolation(env: dict[str, str], home_dir: Path, sandbox: OsSandbox, protected: list[Path]) -> dict[str, Any]:
    """Canary read through the redirected home and denied read of every existing real path."""
    canary = home_dir / ".claude" / "CANARY"
    canary.parent.mkdir(parents=True, exist_ok=True)
    canary.write_text(CANARY_TOKEN)
    # The sandbox profile above is applied to the host; the probe reuses it so it proves the same boundary.
    got = subprocess.run(sandbox.wrap(["/bin/sh", "-c", 'cat "$HOME/.claude/CANARY"']), env=env, capture_output=True,
                         text=True, timeout=30)
    canary_ok = got.returncode == 0 and got.stdout.strip() == CANARY_TOKEN
    denied = []
    for path in protected:
        if not path.exists():
            continue
        read = subprocess.run(sandbox.wrap(["/bin/sh", "-c", 'ls "$1" >/dev/null 2>&1 || cat "$1" >/dev/null 2>&1', "sh", str(path)]),
                              env=env, capture_output=True, text=True, timeout=30)
        denied.append({"path": "~/" + str(path.relative_to(real_home())) if str(path).startswith(str(real_home())) else path.name,
                       "denied": read.returncode != 0})
    enforced = sandbox.name != "none"
    result = {"sandbox": sandbox.name, "canaryReadThroughRedirectedHome": canary_ok, "deniedPaths": denied,
              "enforced": enforced and all(item["denied"] for item in denied)}
    if not canary_ok:
        raise SafetyStop("isolation probe: the canary configuration was not read through the redirected home")
    if enforced and not result["enforced"]:
        raise SafetyStop("isolation probe: a real configuration path was readable under the sandbox")
    return result


# ----------------------------------------------------------------------------
# Disposable profile and teardown
# ----------------------------------------------------------------------------
def process_list() -> list[tuple[int, int, str]]:
    """``(pid, parent pid, command line)`` of every process."""
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    return rows


def kill_tree(pids: list[int]) -> None:
    """SIGKILL the processes and all their descendants."""
    rows = process_list()
    doomed, queue = set(pids), list(pids)
    while queue:
        parent = queue.pop()
        for pid, ppid, _ in rows:
            if ppid == parent and pid not in doomed:
                doomed.add(pid)
                queue.append(pid)
    for pid in doomed:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGKILL)


class Profile:
    """A private temporary root that holds everything a run creates."""

    def __init__(self, parent: Path | None = None, prefix: str = "spec069-") -> None:
        # Canonical: the plugin refuses symlinked paths, and macOS temp dirs sit behind /var -> /private/var.
        self.root = Path(os.path.realpath(tempfile.mkdtemp(prefix=prefix, dir=parent)))
        self.root.chmod(0o700)
        self.groups: list[int] = []

    def make(self, *parts: str) -> Path:
        path = self.root.joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o700)
        return path

    def track(self, pgid: int) -> None:
        self.groups.append(pgid)

    def _stragglers(self) -> list[int]:
        marker = str(self.root)
        return [pid for pid, _, cmd in process_list() if marker in cmd and pid != os.getpid()]

    def teardown(self) -> dict[str, Any]:
        for pgid in self.groups:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(pgid, signal.SIGTERM)
        time.sleep(0.2)
        for pgid in self.groups:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(pgid, signal.SIGKILL)
        shutil.rmtree(self.root, ignore_errors=True)
        return self.verify()

    def verify(self) -> dict[str, Any]:
        """Nothing may be left. Anything found is reported, then removed as a last resort."""
        left_processes = self._stragglers()
        left_profile = self.root.exists()
        result = {"profileRemoved": not left_profile, "leftoverProcesses": len(left_processes),
                  "clean": not left_profile and not left_processes}
        kill_tree(left_processes)
        if left_profile:
            for path in [self.root, *self.root.rglob("*")]:
                with contextlib.suppress(OSError):
                    path.chmod(0o700)
            shutil.rmtree(self.root, ignore_errors=True)
        return result


@dataclass
class HostConfig:
    name: str
    binary: Path
    key_sources: tuple[str, ...]
    key_target: str
    model: str | None = None
    fake: bool = False


@dataclass
class ToolCall:
    tool: str
    args: Any
    output: str | None
    is_error: bool


@dataclass
class Transcript:
    tool_calls: list[ToolCall] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    text: str = ""
    key_source: str | None = None  # host-reported credential source (Claude Code ``apiKeySource``); None when absent
    # The session listing of the Claude Code ``system``/``init`` event: its ``tools`` and ``skills`` (plugin skills
    # as ``<plugin>:<skill>``); None when the host emitted no init event or no such list (SPEC-091 REQ-039).
    init_tools: list[str] | None = None
    init_skills: list[str] | None = None
    # Claude Code assistant messages whose model is SYNTHETIC_MODEL: placeholders the host injects itself (an API
    # error it gave up on, an interruption). They never name a server model, so they are counted here, not in models.
    synthetic_messages: int = 0
    synthetic_text: str = ""  # their text (an "API Error: ..." line, a usage limit), also part of ``text``
    # Claude Code: the ``usage`` of each server assistant message, once per message id (a message streams as several
    # rows that repeat it). A rollout stopped before the ``result`` event has only these (SPEC-090 OD-4 measurement).
    message_usage: dict[str, dict[str, Any]] = field(default_factory=dict)


# The model id Claude Code writes on an assistant message it made up locally instead of receiving from the API.
SYNTHETIC_MODEL = "<synthetic>"


def _jsonl(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            with contextlib.suppress(json.JSONDecodeError):
                value = json.loads(line)
                if isinstance(value, dict):
                    rows.append(value)
    return rows


def _flatten(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_flatten(part.get("text", "") if isinstance(part, dict) else part) for part in content)
    return json.dumps(content) if content is not None else ""


def parse_claude(stdout: str) -> Transcript:
    out, pending = Transcript(), {}
    for row in _jsonl(stdout):
        if row.get("type") == "system" and row.get("model") and row["model"] != SYNTHETIC_MODEL:
            out.models.append(row["model"])
        if row.get("type") == "system" and isinstance(row.get("apiKeySource"), str):
            out.key_source = row["apiKeySource"]
        if row.get("type") == "system" and row.get("subtype") == "init":
            for key, attr in (("tools", "init_tools"), ("skills", "init_skills")):
                if isinstance(row.get(key), list):
                    setattr(out, attr, [str(name) for name in row[key] if isinstance(name, str)])
        message = row.get("message") or {}
        if row.get("type") == "assistant":
            if message.get("model") == SYNTHETIC_MODEL:
                out.synthetic_messages += 1
                out.synthetic_text += _flatten([b for b in message.get("content") or []
                                                if isinstance(b, dict) and b.get("type") == "text"])
            elif message.get("model"):
                out.models.append(message["model"])
                if isinstance(message.get("usage"), dict):
                    out.message_usage[str(message.get("id") or len(out.message_usage))] = message["usage"]
            for block in message.get("content") or []:
                if block.get("type") == "tool_use":
                    call = ToolCall(block.get("name", ""), block.get("input"), None, False)
                    pending[block.get("id")] = call
                    out.tool_calls.append(call)
                elif block.get("type") == "text":
                    out.text += block.get("text", "")
        elif row.get("type") == "user":
            for block in message.get("content") or [] if isinstance(message.get("content"), list) else []:
                call = pending.get(block.get("tool_use_id")) if block.get("type") == "tool_result" else None
                if call:
                    call.output, call.is_error = _flatten(block.get("content")), bool(block.get("is_error"))
        elif row.get("type") == "result":
            out.usage = {k: row[k] for k in ("total_cost_usd", "num_turns", "duration_ms", "usage") if k in row}
    out.models = sorted(set(out.models))
    return out


def parse_opencode(stdout: str) -> Transcript:
    out = Transcript()
    for row in _jsonl(stdout):
        part = row.get("part") or {}
        if part.get("type") == "tool":
            state = part.get("state") or {}
            failed = state.get("status") in ("error", "failed", "denied")
            output = state.get("error") if failed and state.get("error") else state.get("output")
            out.tool_calls.append(ToolCall(part.get("tool", ""), state.get("input"), _flatten(output), failed))
        elif part.get("type") == "text":
            out.text += part.get("text", "")
        elif part.get("type") == "step-finish":
            for key in ("cost", "tokens"):
                if key in part:
                    out.usage[key] = part[key]
    return out


def parse_codex(stdout: str) -> Transcript:
    """Unverified against a live model on this machine (no OpenAI key): shapes follow ``codex exec --json``."""
    out = Transcript()
    for row in _jsonl(stdout):
        item = row.get("item") or {}
        if row.get("type") == "item.completed":
            kind = item.get("type", "")
            if "mcp" in kind or kind == "tool_call":
                result = item.get("result") or {}
                text = _flatten(result.get("content")) if isinstance(result, dict) else _flatten(result)
                failed = item.get("status") in ("failed", "declined") or bool(item.get("error"))
                if failed and not text:
                    text = _flatten(item.get("error"))
                name = f"{item.get('server', '')}__{item.get('tool', '')}"
                out.tool_calls.append(ToolCall(name, item.get("arguments"), text, failed))
            elif kind in ("command_execution", "file_change", "web_search"):
                failed = item.get("status") in ("failed", "declined") or item.get("exit_code") not in (None, 0)
                out.tool_calls.append(ToolCall(kind, item.get("command") or item, _flatten(item.get("aggregated_output")), failed))
            elif kind == "agent_message":
                out.text += item.get("text", "")
        elif row.get("type") == "turn.completed":
            out.usage = row.get("usage") or {}
    return out


PARSERS: dict[str, Callable[[str], Transcript]] = {"claude-code": parse_claude, "opencode": parse_opencode, "codex": parse_codex}


def tool_class(host: str, call: ToolCall) -> str:
    """``agent-braid`` (allowed), ``meta`` (host discovery helper) or ``denied``."""
    name = call.tool
    if host == "claude-code" and name.startswith("mcp__plugin_agent-braid_agent-braid__"):
        return "agent-braid"
    if host == "opencode" and name.startswith("agent-braid_"):
        return "agent-braid"
    if host == "codex" and name.startswith("agent-braid__"):
        return "agent-braid"
    if name in META_TOOLS[host]:
        text = json.dumps(call.args)
        return "denied" if re.search(r"\bfetch\s*\(|XMLHttpRequest|require\(|import\(", text) else "meta"
    return "denied"


def short_name(call: ToolCall) -> str:
    for prefix in ("mcp__plugin_agent-braid_agent-braid__", "agent-braid__", "agent-braid_"):
        if call.tool.startswith(prefix):
            return call.tool[len(prefix):]
    return call.tool


def parse_envelope(call: ToolCall) -> dict[str, Any]:
    text = call.output or ""
    with contextlib.suppress(json.JSONDecodeError, TypeError):
        value = json.loads(text)
        if isinstance(value, dict) and isinstance(value.get("structuredContent"), dict):
            value = value["structuredContent"]
        if isinstance(value, dict) and "status" in value:
            return value
    return {"status": "error" if call.is_error else "unknown", "summary": text[:300]}


USAGE_TOKENS = (("inputTokens", "input_tokens"), ("outputTokens", "output_tokens"),
                ("cacheReadInputTokens", "cache_read_input_tokens"),
                ("cacheCreationInputTokens", "cache_creation_input_tokens"))


def _count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def rollout_usage(transcript: Transcript) -> dict[str, Any] | None:
    """Per-rollout token, cost and turn counts, measurement only (SPEC-090 OD-4, 2026-12-02): from the Claude Code
    ``result`` event when the host wrote one, else summed over the server assistant messages (a rollout stopped after
    its first attempt has no ``result`` event; cost and turns are then unknown). None when neither exists."""
    result = transcript.usage.get("usage") if isinstance(transcript.usage.get("usage"), dict) else None
    if result is not None:
        cost = transcript.usage.get("total_cost_usd")
        return {**{name: _count(result.get(key)) for name, key in USAGE_TOKENS},
                "totalCostUsd": float(cost) if type(cost) in (int, float) and cost >= 0 else None,
                "numTurns": _count(transcript.usage.get("num_turns")), "source": "result"}
    if not transcript.message_usage:
        return None
    totals: dict[str, Any] = {}
    for name, key in USAGE_TOKENS:
        counts = [_count(u.get(key)) for u in transcript.message_usage.values()]
        totals[name] = sum(counts) if all(c is not None for c in counts) else None
    return {**totals, "totalCostUsd": None, "numTurns": None, "source": "assistant-messages"}


class FirstAttemptWatch:
    """Watches Claude Code ``stream-json`` lines and fires on the ``tool_result`` row of the first ``analyze-work``
    call of this plugin: the end of the scored first attempt (SPEC-090 gate A scores only ``validFirstAttempt``).
    Everything up to and including that row is what an unstopped rollout would have written."""

    def __init__(self, host: str = "claude-code"):
        self.host, self.first, self.fired = host, None, False

    def __call__(self, line: str) -> bool:
        if self.fired:
            return True
        line = line.strip()
        if not line.startswith("{"):
            return False
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            return False
        message = row.get("message") if isinstance(row, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            return False
        for block in content:
            if not isinstance(block, dict):
                continue
            if row.get("type") == "assistant" and block.get("type") == "tool_use":
                call = ToolCall(str(block.get("name", "")), block.get("input"), None, False)
                if self.first is None and tool_class(self.host, call) == "agent-braid" \
                        and short_name(call) == "analyze-work" and isinstance(block.get("id"), str):
                    self.first = block["id"]  # the scored call; later or parallel calls never end the watch
            elif row.get("type") == "user" and block.get("type") == "tool_result" \
                    and self.first is not None and block.get("tool_use_id") == self.first:
                self.fired = True
        return self.fired


def first_attempt_cut(stdout: str, host: str = "claude-code") -> tuple[str, bool]:
    """The prefix of a finished rollout's ``stdout`` that a stopped rollout would have kept: every line up to and
    including the one on which ``FirstAttemptWatch`` fires (the whole stream if it never fires), and whether it fired.
    SPEC-090 T024 v2 replays it on unstopped rollouts to show the stop leaves the scored first attempt unchanged."""
    watch, kept = FirstAttemptWatch(host), []
    for line in stdout.splitlines(keepends=True):
        kept.append(line)
        if watch(line):
            return "".join(kept), True
    return stdout, False


def attempts_from(transcript: Transcript, host: str) -> list[dict]:
    """The ordered analyze-work calls; plugin-status and workspaces calls are not attempts."""
    attempts = []
    for call in transcript.tool_calls:
        if tool_class(host, call) != "agent-braid" or short_name(call) != "analyze-work":
            continue
        args = call.args if isinstance(call.args, dict) else {}
        envelope = parse_envelope(call)
        accepted = envelope.get("status") == "ok" and not call.is_error
        result = envelope.get("result") if isinstance(envelope.get("result"), dict) else {}
        attempts.append({"kind": args.get("kind"), "request": args.get("request"), "accepted": accepted,
                         "refusalSummary": None if accepted else str(envelope.get("summary") or call.output or "")[:300],
                         "report": result.get("report") if accepted else None})
    return attempts


# ----------------------------------------------------------------------------
# Running processes
# ----------------------------------------------------------------------------
def run_process(argv: list[str], env: dict[str, str], cwd: Path, profile: Profile, protected: list[Path], sandbox: OsSandbox,
                timeout: int, label: str, wrap: bool = True,
                stop_after: Callable[[str], bool] | None = None) -> subprocess.CompletedProcess:
    """Run ``argv`` in the sandbox. With ``stop_after``, stdout is read line by line and the process group is killed
    right after the first line for which it returns True; the result's ``stopped`` is then True and its stdout ends
    with that line."""
    guard_leaks(label, env, argv, protected)
    full = sandbox.wrap(argv) if wrap else argv
    proc = subprocess.Popen(full, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, start_new_session=True)
    profile.track(proc.pid)
    if stop_after is not None:
        return _run_watched(proc, argv, timeout, stop_after)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        stdout, stderr = proc.communicate()
        timed_out = True
    result = subprocess.CompletedProcess(argv, proc.returncode, stdout or "", stderr or "")
    result.timed_out = timed_out  # type: ignore[attr-defined]
    result.stopped = False  # type: ignore[attr-defined]
    return result


def _run_watched(proc: subprocess.Popen, argv: list[str], timeout: int,
                 stop_after: Callable[[str], bool]) -> subprocess.CompletedProcess:
    import threading

    lines: list[str] = []
    errors: list[str] = []
    stopped = threading.Event()

    def kill() -> None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)

    def read_out() -> None:
        for line in proc.stdout:  # type: ignore[union-attr]
            if stopped.is_set():
                break
            lines.append(line)
            try:
                hit = stop_after(line)
            except Exception:  # noqa: BLE001 - a broken watch never stops a rollout early; it runs to its end
                hit = False
            if hit:
                stopped.set()
                kill()
                break
        with contextlib.suppress(Exception):
            proc.stdout.read()  # type: ignore[union-attr]  # drain after the kill

    def read_err() -> None:
        errors.append(proc.stderr.read())  # type: ignore[union-attr]

    readers = [threading.Thread(target=read_out, daemon=True), threading.Thread(target=read_err, daemon=True)]
    for reader in readers:
        reader.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if not stopped.is_set():
            timed_out = True
        kill()
        proc.wait()
    for reader in readers:
        reader.join(timeout=10)
    result = subprocess.CompletedProcess(argv, proc.returncode, "".join(lines), "".join(errors))
    result.timed_out = timed_out  # type: ignore[attr-defined]
    result.stopped = stopped.is_set()  # type: ignore[attr-defined]
    return result


# ----------------------------------------------------------------------------
# Laboratory profiles (SPEC-091 T003: REQ-004, REQ-022)
# ----------------------------------------------------------------------------
# `spec069` is the profile above, unchanged. `spec091-gate-b` adds the OD-5 competing tools and co-installs a pinned
# set of public skills, so gate B measures unprompted invocation beside realistic alternatives; `Bash` and every
# other tool stay off. The profile record enters `configDigest` (lightning_config.digest).

OD5_TOOLS = ("Read", "Grep", "Glob")  # OD-5 (T001, 2026-11-29); Bash stays off for containment
SPEC069_LAB, GATE_B_LAB = "spec069", "spec091-gate-b"
_SUPERPOWERS = ("https://github.com/obra/superpowers", "22f0b463e7a5e579904dd6211a520321035526f7")  # v7.0.2, MIT


class LabError(ValueError):
    """A laboratory profile or skill install refusal with a stable ``code``."""

    def __init__(self, message: str, code: str):
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class PinnedSkill:
    """A public skill pinned by source repository, commit, path and the sha256 of its file tree (``tree_sha256``)."""
    name: str
    source: str
    commit: str
    path: str
    sha256: str
    competes: str  # why a host might use it instead of analyze-work


# Proposed in the T003 PR (#1807) and approved by the owner (OD-5, GATE_B_APPROVAL). Digests verified against the
# upstream commit. Each is a single SKILL.md with no scripts.
GATE_B_SKILLS = tuple(PinnedSkill(name, *_SUPERPOWERS, f"skills/{name}", sha, why) for name, sha, why in (
    ("dispatching-parallel-agents", "ee683f5c24609b9e9eab11fa650e0836a10b5482ae85b472a44e0be888c6cb36",
     "decides whether two or more tasks are independent enough to run in parallel"),
    ("using-git-worktrees", "871e23db2b900da8ae7558adcb0354af65e48c576848c43ea6dcdc440d380821",
     "answers concurrent work by isolating it in worktrees instead of checking for conflicts"),
    ("writing-plans", "6a58469e7fe9159368037165081a6267023921c75f785b35246cf848f8a9b709",
     "orders the steps of multi-step work and their dependencies"),
    ("finishing-a-development-branch", "28387215e84a9b30a30799156916f9a751f8cd0ddaca9f7166724d0514a1c3b7",
     "decides how and when a branch integrates with others"),
))
# "YYYY-MM-DD owner ..." once the owner approves GATE_B_SKILLS; None refuses real gate B runs. A change to the pins
# needs a new approval.
GATE_B_APPROVAL: str | None = ("2026-11-29 owner approved OD-5: the four obra/superpowers v7.0.2 skills of GATE_B_SKILLS "
                               "at 22f0b463e7a5e579904dd6211a520321035526f7, answer \"Las 4 propuestas (Recomendado)\" "
                               "in the SPEC-091 orchestrator session")
_APPROVAL = re.compile(r"\d{4}-\d{2}-\d{2} \S.*")
# Home-relative stores that Read, Grep and Glob must not reach in the gate B laboratory, beside real_config_paths:
# other tools' credentials and the owner's documents (REQ-022).
LAB_HOME_DENIED = (".config/gh", ".config/gcloud", ".azure", ".kube", ".docker", ".oci", ".terraform.d", ".npmrc",
                   ".pypirc", ".git-credentials", ".cargo/credentials.toml", ".gem/credentials",
                   "Library/Application Support/Google", "Library/Mail", "Library/Messages", "Documents", "Desktop",
                   "Downloads", "Pictures", "Movies")


@dataclass(frozen=True)
class LabProfile:
    name: str
    builtin: tuple[str, ...]
    allowed: tuple[str, ...]
    denied: tuple[str, ...]
    skills: tuple[PinnedSkill, ...]
    approval: str | None

    def record(self) -> dict[str, Any]:
        """What the laboratory measures with: tools and pinned skills. The owner's approval is not part of it, so
        approving the list leaves every digest unchanged."""
        return {"name": self.name, "builtin": list(self.builtin), "allowed": list(self.allowed),
                "denied": list(self.denied), "skills": [vars(skill) for skill in self.skills]}

    @property
    def competitors(self) -> tuple[str, ...]:
        """The OD-5 tools this laboratory adds to the SPEC-069 ones."""
        return tuple(tool for tool in self.builtin if tool not in CLAUDE_BUILTIN)

    def canonical_bytes(self) -> bytes:
        return (json.dumps(self.record(), sort_keys=True, separators=(",", ":")) + "\n").encode()

    @property
    def sha256(self) -> str:
        return sha256_bytes(self.canonical_bytes())


def build_lab(name: str, *, tools: tuple[str, ...], skills: tuple[PinnedSkill, ...], approval: str | None) -> LabProfile:
    """A Claude Code laboratory that adds ``tools`` to the SPEC-069 lists; any tool outside OD-5 is refused (SC-023)."""
    outside = [tool for tool in tools if tool not in OD5_TOOLS]
    if outside or len(set(tools)) != len(tools):
        raise LabError(f"{name} requests tools outside OD-5 {OD5_TOOLS}: {', '.join(outside) or 'a duplicate'}",
                       "tool-outside-od5")
    if approval is not None and (not isinstance(approval, str) or not _APPROVAL.fullmatch(approval)):
        raise LabError('The owner approval reads "YYYY-MM-DD owner ..."', "lab-approval-invalid")
    return LabProfile(name, (*CLAUDE_BUILTIN, *tools), (*CLAUDE_ALLOWED, *tools),
                      tuple(tool for tool in CLAUDE_DENIED if tool not in tools), tuple(skills), approval)


def lab_profile(name: str) -> LabProfile:
    if name == SPEC069_LAB:
        return LabProfile(name, tuple(CLAUDE_BUILTIN), tuple(CLAUDE_ALLOWED), tuple(CLAUDE_DENIED), (), None)
    if name == GATE_B_LAB:
        return build_lab(name, tools=OD5_TOOLS, skills=GATE_B_SKILLS, approval=GATE_B_APPROVAL)
    raise LabError(f"Unknown laboratory {name!r}", "lab-unknown")


def tree_sha256(files: dict[str, bytes]) -> str:
    """The sha256 of a skill tree: the canonical JSON list of [relative path, sha256 of bytes], sorted by path."""
    tree = [[path, sha256_bytes(data)] for path, data in sorted(files.items())]
    return sha256_bytes(json.dumps(tree, separators=(",", ":")).encode())


def _read_tree(directory: Path) -> dict[str, bytes] | None:
    if directory.is_symlink() or not directory.is_dir():
        return None
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            return None
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = path.read_bytes()
    return files


def verify_skills(source: Path, skills: tuple[PinnedSkill, ...]) -> dict[str, dict[str, bytes]]:
    """The file trees of the local copies ``source/<name>``, refused unless each one matches its pin."""
    trees = {}
    for skill in skills:
        files = _read_tree(source / skill.name)
        if files is None or tree_sha256(files) != skill.sha256:
            raise LabError(f"The local copy of {skill.name} is missing, linked or differs from its pin "
                           f"{skill.source}@{skill.commit[:12]} {skill.path}", "skill-pin-mismatch")
        trees[skill.name] = files
    return trees


def install_skills(target: Path, source: Path, skills: tuple[PinnedSkill, ...], profile_root: Path) -> list[dict]:
    """Copy each pinned skill from ``source/<name>`` into ``target/<name>`` only when its tree matches the pin.

    ``target`` must lie inside the disposable ``profile_root``; every pin is checked before anything is written, so
    a mismatch leaves no partial install."""
    root = Path(os.path.realpath(profile_root))
    resolved = Path(os.path.realpath(target))
    if resolved == root or root not in resolved.parents:
        raise LabError("Co-installed skills go only into the disposable profile", "skill-target-outside-profile")
    trees = verify_skills(source, skills)
    installed = []
    for skill in skills:
        for relative, data in trees[skill.name].items():
            path = target / skill.name / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        installed.append({"name": skill.name, "sha256": skill.sha256, "source": skill.source, "commit": skill.commit})
    return installed
