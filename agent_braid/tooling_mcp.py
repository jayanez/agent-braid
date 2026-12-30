# SPDX-License-Identifier: AGPL-3.0-only
"""Optional, bounded MCP tooling adapter over Agent Braid's existing APIs.

The MCP SDK is deliberately imported only by :func:`create_server` and
:func:`serve_stdio`; importing Agent Braid's core never requires the extra.
This module exposes no grant-issuance API or arbitrary command dispatch.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
import hashlib
import itertools
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit
import uuid

from . import __version__
from . import analysis, analyze_work_schema, git_adapter, git_analysis_env, git_place, mcp_runtime
from . import git_replay, git_runtime, runtime_policy, runtime_scheduler
# Imported here and not at the call: an update can delete the directory this server runs from.
from . import units
from .git_process import GitCommandBudget, GitInfrastructureFailure

SCHEMA_VERSION = "agent-braid-tooling/v0.1"  # envelope, output schema and provenance stamp (SPEC-060 scope B)
SURFACE_VERSION = "agent-braid-tooling/v0.2"  # server surface contract: capabilities and prompt names
MAX_FRAME_BYTES = 1024 * 1024
MAX_INPUT_DEPTH = 32
MAX_OPERATIONS = 32
MAX_IDENTIFIER_BYTES = 256
INLINE_RESULT_BYTES = 256 * 1024
# A tool reply carries the envelope twice, as text and as structured content. A units reply is held
# under INLINE_RESULT_BYTES as delivered; this much is left for the JSON-RPC frame around it and for
# what the plugin adds to the envelope.
REPLY_MARGIN_BYTES = 4 * 1024
MAX_SUMMARY_BYTES = 16 * 1024
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_INVENTORY_BYTES = 32 * 1024 * 1024
MAX_INVENTORY_ARTIFACTS = 128
MAX_EXPIRED_IDS = 4096  # evicted artifact ids remembered, so that a late read says why it fails
# A frame over MAX_FRAME_BYTES is read up to its newline and dropped, within this many bytes.
MAX_DRAIN_BYTES = 16 * MAX_FRAME_BYTES
# Git commands of one analysis: a source costs a bounded number and one more for each file too large for a batch
# (see git_adapter). The wall clock, below CALL_TIMEOUT_SECONDS, is the limit that matters.
GIT_MAX_COMMANDS = 100_000
GIT_WALL_SECONDS = 300.0
GIT_MAX_OUTPUT_BYTES = 256 * 1024 * 1024
CHUNK_BYTES = 128 * 1024
MAX_RESOURCE_RESPONSE_BYTES = 256 * 1024
MAX_ACTIVE_CALLS = 4
CALL_TIMEOUT_SECONDS = 360
_HASH = re.compile(r"^[0-9a-f]{64}$")
_UINT = re.compile(r"^(0|[1-9][0-9]*)$")


class ToolingError(ValueError):
    """A bounded, expected refusal at the adapter boundary.

    `code` is a refusal code chosen at the raise site, never derived from the message. Unclassified raise
    sites keep `other`. Telemetry records `code` only when it is in its closed `refusal-reason` vocabulary
    and files any other code, such as SPEC-079's `units-cannot-answer-independence`, as `other`.
    """

    code = "other"

    def __init__(self, message: str = "", code: str | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code


@dataclass(frozen=True)
class ToolingConfig:
    """Operator-selected roots and capabilities, fixed before server launch."""

    source_root: Path
    result_parent: Path
    grant_store: Path | None = None
    runtime_enabled: bool = False
    worktree_roots: tuple[Path, ...] = ()
    telemetry: str = "off"
    system_one: str = "off"
    # Worktree roots that are registered and were already gone at launch. They grant nothing: a
    # request that names one is told so, in place of the refusal for a path that nobody registered.
    stale_worktree_roots: tuple[Path, ...] = ()

    def __post_init__(self) -> None:
        if self.telemetry not in {"off", "local"}:
            raise ToolingError("Telemetry mode must be off or local")
        if self.system_one not in {"off", "shadow", "advise"}:
            raise ToolingError("System One mode must be off, shadow or advise")
        source = self._reached(self.source_root)
        results = self._reached(self.result_parent)
        if not source.is_dir() or not results.is_dir():
            raise ToolingError("Configured source and result roots must be existing directories", code="registry-root-missing")
        if results == source or results.is_relative_to(source) or source.is_relative_to(results):
            raise ToolingError("Configured source and result roots must be disjoint", code="registry-unsafe-path")
        roots = {source}
        for candidate in self.worktree_roots:
            resolved = self._reached(candidate)
            if not resolved.is_dir():
                raise ToolingError("Configured worktree roots must be directories", code="registry-root-missing")
            roots.add(resolved)
        for read_root in roots:
            if _paths_overlap(results, read_root):
                raise ToolingError("Configured result root must be disjoint from source and worktree roots", code="registry-unsafe-path")
        grant = None
        if self.grant_store is not None:
            requested_grant = Path(self.grant_store).expanduser().absolute()
            if requested_grant.is_symlink():
                raise ToolingError("Grant store cannot be a symbolic link", code="registry-unsafe-path")
            grant = requested_grant.resolve(strict=False)
            if (any(_paths_overlap(grant, read_root) for read_root in roots)
                    or _paths_overlap(grant, results)):
                raise ToolingError("Grant store must be outside source and result roots", code="registry-unsafe-path")
        if self.runtime_enabled and grant is None:
            raise ToolingError("Runtime mode requires an operator-configured grant store", code="grant-missing")
        object.__setattr__(self, "source_root", source)
        object.__setattr__(self, "result_parent", results)
        object.__setattr__(self, "grant_store", grant)
        object.__setattr__(self, "worktree_roots", tuple(sorted(roots, key=str)))
        object.__setattr__(self, "stale_worktree_roots", tuple(sorted(
            {Path(candidate).expanduser().resolve(strict=False) for candidate in self.stale_worktree_roots}, key=str)))

    @staticmethod
    def _reached(path: Path) -> Path:
        """The directory that a configured path names, refused when a link of another user can be on the way to it.

        A path without links passes also where another user can change the place: each call asks for that, and a run
        that was started must stay visible."""
        try:
            return git_place.reached(path)
        except git_place.Elsewhere as exc:
            from .plugin_registry import place_remedy
            raise ToolingError(f"The configured directory {path} is not accepted: {exc}{place_remedy(exc)}",
                               code="registry-unsafe-path") from exc


def _json_bytes(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
        raise ToolingError("Input is not bounded JSON data", code="arguments-invalid") from exc


def _paths_overlap(left: Path, right: Path) -> bool:
    """Return true when either normalized path contains the other."""
    return left == right or left.is_relative_to(right) or right.is_relative_to(left)


def _check_depth(value: Any, depth: int = 0) -> None:
    if depth > MAX_INPUT_DEPTH:
        raise ToolingError("Input exceeds the maximum nesting depth", code="arguments-invalid")
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ToolingError("Object keys must be strings", code="arguments-invalid")
            _check_depth(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _check_depth(child, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ToolingError("Non-finite numbers are not supported", code="arguments-invalid")


def _bounded_input(value: Any) -> bytes:
    _check_depth(value)
    raw = _json_bytes(value)
    if len(raw) > MAX_FRAME_BYTES:
        raise ToolingError("Input exceeds the 1 MiB adapter limit", code="arguments-invalid")
    return raw


_PATH_REFUSAL = "Git repository or worktree path is outside the configured source root or operator allowlist"
# What each path field accepts. The plugin shows both values in plugin-status.
_REPOSITORY_FORM = "the configured source root (sourceRoot in plugin-status)"
_WORKTREE_FORM = "the source root or a registered worktree root (worktreeRoots in plugin-status)"


_WORKTREE_GONE = "The registered worktree no longer exists"
_WORKTREE_GONE_FORM = ("a worktree that exists: create it again, or remove it from the registry with "
                       "plugin setup --prune-stale (plugin doctor prints the whole command)")


def _registered_and_gone(value: str, registered: set[Path]) -> bool:
    """Whether a path is a registered worktree root with nothing there any more.

    Only a registered root is told apart: the registry already lists it, so the answer says
    nothing of a path that nobody registered (SPEC-069 REQ-007).
    """
    try:
        path = Path(value).expanduser().resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return False
    return path in registered and not path.exists()


def _path_refusal(pointer: str, expected: str) -> analysis.InvalidAnalysis:
    """One text for a missing path and for an existing path outside the roots (SPEC-069 REQ-007).

    The pointer names the request field; the answer still does not say whether the path exists.
    """
    return analysis.InvalidAnalysis(_PATH_REFUSAL, pointer=pointer, expected=expected)


@contextmanager
def _refusing_other_git_data(pointer: str):
    """Turn a root whose Git data is not its own (`git_place.Elsewhere`) into a refusal that names its field.

    Git would follow it and answer with the commits and file names of a repository that nobody registered. The
    checks run before each analysis: a root can become such a pointer after it was registered.
    """
    try:
        yield
    except git_place.Elsewhere as exc:
        refusal = _Unsettled if isinstance(exc, git_place.Unsettled) else analysis.InvalidAnalysis
        remedy = "; `agent-braid plugin doctor` names it and says what to do" if exc.open else ""
        raise refusal(f"Git checkout is not accepted: {exc}{remedy}", pointer=pointer,
                      expected="a checkout whose Git data is its own") from None


class _Unsettled(analysis.InvalidAnalysis):
    """The refusal for a checkout that may have been exchanged, or in which somebody only worked."""


def _from_held_checkouts(named: list[tuple[str, str]], budget: GitCommandBudget, work):
    """The result of ``work()``, for which Git reads in each checkout of ``(path, field)`` the repository that the files
    of the checkout name.

    The files are read before Git starts, and Git is asked for the same. At the end the place is checked again, also
    after an error, whose text can depend on what Git read: a place that was exchanged meanwhile gives a refusal.
    Ordinary writes can look like an exchange. So ``work``, which changes nothing, is done a second time when nothing is
    in another place, unless half of the time is over. Nothing of the first time is kept.
    """
    held: dict[Path, tuple[str, git_place.Held]] = {}
    for value, pointer in named:
        try:
            # `work` follows the path of the request again, so a link in it must not be one that another user can change.
            path = git_place.reached(value)
        except git_place.Elsewhere as exc:
            raise analysis.InvalidAnalysis(f"Git checkout is not accepted: {exc}; give the registered path itself",
                                           pointer=pointer, expected="a path without links of another user") from None
        if path not in held:
            with _refusing_other_git_data(pointer):
                held[path] = pointer, git_place.Held(path, partial(git_place.place, path, configured=True))

    def once():
        try:
            for path, (pointer, checkout) in held.items():
                with _refusing_other_git_data(pointer):
                    git_adapter.confirm_place(path, checkout.found[1], budget)
            return work()
        finally:
            for pointer, checkout in held.values():
                with _refusing_other_git_data(pointer):
                    checkout.check()
    try:
        return once()
    except _Unsettled:
        if time.monotonic() - budget.started_at > budget.wall_seconds / 2:
            raise
    for pointer, checkout in held.values():
        with _refusing_other_git_data(pointer):
            checkout.renew()
    budget.commands = budget.output_bytes = 0  # these limits are of one analysis; the time is of the whole call
    return once()


def _permitted_path(value: str, allowed: set[Path]) -> bool:
    try:
        return Path(value).expanduser().resolve(strict=True) in allowed
    except (OSError, RuntimeError, ValueError):
        return False


def _require_git_structure(request: dict[str, Any]) -> None:
    """Fixed-text structural checks that precede any filesystem access."""
    def need(ok: bool, message: str, pointer: str, expected: str) -> None:
        if not ok:
            raise analysis.InvalidAnalysis(message, pointer=pointer, expected=expected)
    need(isinstance(request["repository"], str) and bool(request["repository"].strip()),
         "invalid repository", "/repository", "a non-blank string")
    operations = request["operations"]
    need(isinstance(operations, list) and len(operations) >= 2,
         "at least two Git operations are required", "/operations", "an array of at least two operations")
    for index, operation in enumerate(operations):
        here = f"/operations/{index}"
        need(isinstance(operation, dict), "Git operations must be objects", here, "an operation object")
        source = operation.get("source")
        need(isinstance(source, dict), "Git operation source is invalid", f"{here}/source",
             "an object {kind: \"commit\", revision: <branch or commit>} or {kind: \"worktree\", path}")
        if source.get("kind") == "worktree":
            need(isinstance(source.get("path"), str) and bool(source["path"].strip()),
                 "Git operation source is invalid", f"{here}/source/path", "a non-blank string")


def _operation_count(request: Any) -> int:
    if isinstance(request, list):
        return len(request)
    if isinstance(request, dict):
        for key in ("operations", "tasks", "units"):
            value = request.get(key)
            if isinstance(value, list):
                return len(value)
    return 0


def _validate_operation_bounds(request: Any) -> None:
    count = _operation_count(request)
    if count > MAX_OPERATIONS:
        raise ToolingError("Request exceeds the 32-operation adapter limit", code="arguments-invalid")
    values = request if isinstance(request, list) else (
        request.get("operations", []) if isinstance(request, dict) else [])
    for item in values if isinstance(values, list) else []:
        if isinstance(item, dict):
            for key in ("instanceId", "attemptId"):
                value = item.get(key)
                if value is not None and len(str(value).encode("utf-8")) > MAX_IDENTIFIER_BYTES:
                    raise ToolingError("Operation identifier exceeds 256 bytes", code="arguments-invalid")


def _digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _delivered_bytes(envelope: dict[str, Any]) -> int:
    """The bytes a tool reply spends on `envelope`: once as structured content and once as a JSON string."""
    text = _json_bytes(envelope)
    return len(text) + len(json.dumps(text.decode("utf-8"), ensure_ascii=False).encode("utf-8"))


class _UnitsRedirect(ToolingError):
    """SPEC-079 REQ-002: a refusal that carries the constructed AIM envelope (coverage partial) as its result."""

    def __init__(self, message: str, result: dict[str, Any]):
        super().__init__(message, code="units-cannot-answer-independence")
        self.result = result


_UNITS_REDIRECT = (
    "units cannot report independence: its coverage is always partial, so disjoint units only come back "
    "unknown. For a parallel or overlap question call analyze-work with kind aim (copyable example in the "
    "agent-braid-analyze skill). result.constructedRequest is an AIM envelope to edit; set coverage complete "
    "only if every touched file is named. [units-cannot-answer-independence]"
)


def _units_disjoint(records: list[dict[str, Any]]) -> bool:
    """True when two or more constructed units are pairwise disjoint (SPEC-079 REQ-001).

    Disjoint means that the analyzer's path rule (`analysis.footprint_overlaps`, which applies
    `footprint_overlap.compare`) decides every pair, and decides it disjoint: no dependency edge, no
    path of one unit equal to or inside a path of another with a write-like effect
    (`analysis.WRITE_LIKE`) on either, and no pair of paths the rule leaves undecided. Units
    coverage is always partial, so every such pair is `unknown`. Any dependent, conflicting or
    undecided pair, or a single unit, keeps the units path: a conflict is reported as one, and an
    undecided pair stays `unknown`, as it would under `aim`, where the redirect would send the
    caller for nothing.

    It would also be for nothing when no pair could be independent under `aim` with complete
    coverage: the analyzer never calls a pair independent when either side has an effect kind of
    `analysis.EXTERNAL_OR_TRANSFORMING` (call, transform, emit, delete, deploy). So the units are
    redirected only when at least two of them have none of those kinds; otherwise they keep the
    units path and every pair is `unknown`.

    What the rule leaves undecided between two constructed units resources: a path under a
    directory that the other unit spells in another letter case, `*` or `[`, `%`, a trailing dot or
    space, and quotation marks around a name. `units.construct` has already refused a `..` segment
    and two resources that differ only in letter case, and the rule reads a `repo://` resource only
    up to its first `#` or `?`: `a#1.py` and `a#2.py` are one path here, so they conflict, and
    `Src/a.py` against `src/b.py` is disjoint.
    """
    if len(records) < 2 or any(record["dependencies"] for record in records):
        return False
    footprints = []
    for record in records:
        effects: dict[str, set[str]] = {}
        for effect in record["effects"]["declared"]:
            effects.setdefault(effect["resource"], set()).add(effect["kind"])
        footprints.append(effects)
    decidable = [effects for effects in footprints
                 if not any(kinds & analysis.EXTERNAL_OR_TRANSFORMING for kinds in effects.values())]
    if len(decidable) < 2:
        return False
    for left, right in itertools.combinations(footprints, 2):
        _, written, undecided = analysis.footprint_overlaps(left, right)
        if written or undecided:
            return False
    return True


def _core_failure_types() -> tuple[type[BaseException], ...]:
    return (ToolingError, mcp_runtime.InvalidMcpRuntime,
            analysis.InvalidAnalysis, git_adapter.InvalidGitAnalysis,
            git_runtime.InvalidGitRuntime, git_replay.InvalidGitReplay,
            runtime_policy.InvalidRuntimePolicy,
            runtime_scheduler.InvalidRuntimeSchedule,
            GitInfrastructureFailure, OSError, UnicodeError)


_RUNTIME_TOOLS = frozenset({"status", "execute", "recover", "verify"})
# The tools that hold every checkout they read for the whole call (`_from_held_checkouts`).
_HOLDING_TOOLS = frozenset({"analyze-work", "analyze", "prepare"})
# The tools for a run that was started: they also answer when the source is no longer accepted (`_source_limits`).
_STARTED_RUN_TOOLS = frozenset({"status", "verify", "recover"})


def _failure_code(exc: BaseException) -> str:
    """Refusal bucket of a core failure, by exception type only (never by message)."""
    if isinstance(exc, ToolingError):
        return exc.code
    if isinstance(exc, (analysis.InvalidAnalysis, git_adapter.InvalidGitAnalysis)):
        return "arguments-invalid"
    return "other"


def _status_for_error(exc: BaseException) -> str:
    text = str(exc).lower()
    if "unavailable in the configured capability mode" in text:
        return "refused"
    if isinstance(exc, (FileNotFoundError, TimeoutError, GitInfrastructureFailure)) or any(
            phrase in text for phrase in ("unavailable observation", "git observation failed", "source changed during observation")):
        return "unknown"
    return "refused"


def _validate_call_shape(name: str, args: Any) -> None:
    if not isinstance(args, dict):
        raise ToolingError("Tool arguments must be an object", code="arguments-invalid")
    shapes = {
        "analyze-work": ({"kind", "request"}, {"kind", "request"}),
        "analyze": ({"request"}, {"request"}),
        "prepare": ({"request", "runDirectory"}, {"request", "runDirectory", "mode"}),
        "status": ({"plan"}, {"plan"}),
        "verify": ({"plan"}, {"plan"}),
        "execute": ({"plan", "grantId"}, {"plan", "grantId"}),
        "recover": ({"plan", "grantId", "action"}, {"plan", "grantId", "action"}),
    }
    required, allowed = shapes.get(name, (set(), set()))
    if not required or not required <= set(args) or not set(args) <= allowed:
        # Schema-defined names only; the names the caller sent are not echoed.
        form = "" if not required else "; expected the arguments " + ", ".join(sorted(required)) + (
            " and optionally " + ", ".join(sorted(allowed - required)) if allowed - required else "")
        raise ToolingError("Tool arguments do not match the declared input schema" + form, code="arguments-invalid")
    _bounded_input(args)


async def _settle_cancelled_worker(worker: asyncio.Task[Any], event: threading.Event) -> None:
    """Signal cancellation and wait for the worker so effects cannot be abandoned.

    Git subprocesses enforce command/end-to-end budgets and terminate on the event.
    This cannot bound a filesystem syscall stalled below Python; waiting for that
    worker to settle is intentional because returning early could misstate effects.
    """
    event.set()
    try:
        import anyio
    except ImportError:  # Core-only installations never require the optional SDK stack.
        try:
            await asyncio.shield(worker)
        except BaseException:
            pass
        return
    with anyio.CancelScope(shield=True):
        try:
            await asyncio.shield(worker)
        except BaseException:
            pass


def _pair_counts(value: Any) -> str | None:
    """`3 conflicting, 1 ordered, 2 unknown` for a result that holds a report; None otherwise."""
    try:
        counts = value["report"]["summary"]["classifications"]
        return ", ".join(f"{counts[name]} {name}" for name in
                         ("conflicting", "ordered", "unknown", "independent-candidate") if counts[name])
    except (KeyError, TypeError):
        return None


def _summary(operation: str, status: str, result: Any = None, error: str | None = None,
             pairs: str | None = None) -> str:
    if error:
        value = f"{operation} {status}: {error}"
    elif pairs is not None:
        value = f"{operation} completed; pairs: {pairs or 'none'}"
    elif isinstance(result, dict):
        domain = result.get("status") or result.get("classification")
        if domain is None and isinstance(result.get("report"), dict):
            domain = result["report"].get("status")
        value = f"{operation} completed; core outcome: {domain}" if domain else f"{operation} completed with a valid core result"
    else:
        value = f"{operation} completed with a valid core result"
    raw = value.encode("utf-8")
    if len(raw) > MAX_SUMMARY_BYTES:
        value = raw[:MAX_SUMMARY_BYTES].decode("utf-8", "ignore")
    return value


@dataclass(frozen=True)
class _Artifact:
    artifact_id: str
    run_id: str
    data: bytes
    media_type: str
    expected_digest: str
    expected_size: int
    operation: str = ""
    order: int = 0


# Evidence of these operations can be produced again by repeating the call, and no plan, grant or
# run refers to it, so it is what the inventory gives up when it is full.
_READ_ONLY_EVIDENCE = frozenset({"analyze-work", "analyze"})
# Evidence of these operations is an observation of a run, which the same call takes again, and no
# plan, grant or run refers to an artifact id. The newest of each per run stays; older ones are given
# up like read-only evidence, so that asking for the status of one run many times cannot fill the
# inventory. Undo: empty this set, and every status and verify artifact is kept again.
_RUN_INSPECTION = frozenset({"status", "verify"})
_EXPIRED = ("Owned evidence expired: it was removed to make room for newer results; "
            "repeat the call to produce it again")
_INVENTORY_FULL = ("Owned evidence inventory is full of evidence that runs refer to; "
                   "read the evidence you still need, then restart this local server")
_CALLS_FULL = "Adapter concurrency limit is full; retry after an active call completes"
_SPACE_RESERVED = "Evidence space is reserved by the active calls; retry after an active call completes"
_artifact_order = itertools.count(1)  # one sequence for every service of the process


@dataclass
class ToolingService:
    config: ToolingConfig
    artifacts: dict[str, _Artifact] = field(default_factory=dict)
    plans: dict[str, dict[str, Any]] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)
    runtime: mcp_runtime.RuntimeTools | None = None
    reserved_bytes: int = 0
    active_calls: int = 0
    expired: dict[str, None] = field(default_factory=dict)  # ids of evicted artifacts, oldest first
    newest: str | None = None  # id of the artifact stored last: the result that was just answered
    held: dict[str, int] = field(default_factory=dict)  # artifact id -> thread of the active call that stored it
    latest: dict[tuple[str, str], str] = field(default_factory=dict)  # (run, status or verify) -> its newest artifact
    call: threading.local = field(default_factory=threading.local)  # the call that runs on this thread
    analyze_skill = "agent-braid-analyze"  # the name this surface gives the analyze skill

    def __post_init__(self) -> None:
        # RuntimeTools enforces the established path and request boundary. Its
        # grant path is inert unless explicit runtime capability is enabled.
        grant_path = self.config.grant_store or (self.config.result_parent / ".disabled-grants")
        self.runtime = mcp_runtime.RuntimeTools(
            self.config.source_root, self.config.result_parent, grant_path)

    @property
    def tools(self) -> tuple[str, ...]:
        if self.config.runtime_enabled:
            return ("analyze-work", "analyze", "prepare", "status", "execute", "recover", "verify")
        return ("analyze-work", "analyze", "prepare")

    def invoke(self, name: str, args: Any, cancelled: threading.Event,
               observation: Any = None) -> dict[str, Any]:
        """Run one call. A caller that owns the measurement (the plugin router) passes its telemetry
        `observation`; the service then only reports the refusal reason into it and never records."""
        try:
            if observation is None:
                envelope = self._invoke_measured(name, args, cancelled)
            else:
                envelope = self._invoke(name, args, cancelled, observation)
            if self.config.system_one in {"shadow", "advise"}:  # advise also records shadow episodes
                self._shadow(name, args, envelope)
            return envelope
        finally:
            self.call.__dict__.pop("constructed", None)

    def _shadow(self, name: str, args: Any, envelope: dict[str, Any]) -> None:
        """SPEC-066: hand the final report to the off-request worker; never changes the envelope.

        Only the report (or the encoded artifact holding it) is extracted here, and the
        already-validated request and the configured source root are passed by
        reference; decoding, feature derivation, salting and the store write all happen
        on the worker thread.
        """
        try:
            if name not in {"analyze", "analyze-work"} or envelope.get("status") != "ok":
                return
            source = envelope.get("result")
            if type(source) is dict and source.get("type") == "evidence-artifact-reference":
                with self.lock:
                    artifact = self.artifacts.get(source.get("artifactId"))
                source = artifact.data if artifact is not None else None
            elif type(source) is dict:
                source = source.get("report")  # the Git replay `analyze` result carries none
            if type(source) not in {dict, bytes}:
                return
            kind = args.get("kind", "aim") if name == "analyze-work" else "aim"
            request = args.get("request")
            if kind == "units":
                # The episode is derived from the constructed AIM records, not the declaration. The
                # result carries a reference in their place, so they come from the call itself.
                request = getattr(self.call, "constructed", None)
            from . import system_one_shadow
            system_one_shadow.submit(name, kind, source, request, str(self.config.source_root))
        except Exception:
            # Never alters the envelope, but a failure is counted, not dropped (SPEC-069 REQ-014).
            from . import system_one_shadow
            system_one_shadow.note_refusal("internal-error")

    def _invoke_measured(self, name: str, args: Any, cancelled: threading.Event) -> dict[str, Any]:
        if self.config.telemetry == "off":
            return self._invoke(name, args, cancelled)
        from .tooling_telemetry import mcp_operation, observe
        operation = mcp_operation(name)
        with observe("local", "mcp", operation) as observation:
            envelope = self._invoke(name, args, cancelled, observation)
            observation.complete(operation, envelope, cancelled)
            return envelope

    def _refused(self, observation: Any, code: str, name: str, message: str, **kwargs: Any) -> dict[str, Any]:
        if observation is not None:
            observation.reason = code
        return self._envelope(name, "refused", None, message, **kwargs)

    @git_analysis_env.asked_once()
    def _invoke(self, name: str, args: Any, cancelled: threading.Event,
                observation: Any = None) -> dict[str, Any]:
        if name not in self.tools:
            return self._refused(observation, "grant-missing" if name in _RUNTIME_TOOLS else "arguments-invalid",
                                 name, "Tool is unavailable in the configured capability mode")
        try:
            _validate_call_shape(name, args)
            if name in {"analyze", "prepare"}:
                _validate_operation_bounds(args["request"])
        except ToolingError as exc:
            return self._refused(observation, exc.code, name, self._safe_error(exc), input_value=args)
        with self.lock:
            refusal = self._admit()
            if refusal is not None:
                return self._refused(observation, refusal[0], name, refusal[1])
            self.reserved_bytes += MAX_ARTIFACT_BYTES
            self.active_calls += 1
        self.call.admitted = True
        limits: list[str] = []
        try:
            _bounded_input(args)
            if cancelled.is_set():
                raise ToolingError("Call cancelled before dispatch")
            limits = self._source_limits(name)
            if name == "analyze-work":
                value = self._analyze_work(args, cancelled)
            else:
                assert self.runtime is not None
                if name in {"analyze", "prepare"}:
                    value = self._from_held_source(args["request"], cancelled,
                                                   partial(self.runtime.invoke, name, args, cancelled))
                else:
                    value = self.runtime.invoke(name, args, cancelled)
            if cancelled.is_set():
                raise ToolingError("Call cancelled; inspect the owned run before retrying")
            plan = args.get("plan") if isinstance(args, dict) else None
            if isinstance(plan, dict) and isinstance(plan.get("runtimeManifest"), dict):
                self._register_plan(plan)
            return self._envelope(name, "ok", value, input_value=args,
                                  plan_override=plan if isinstance(plan, dict) else None,
                                  units=name == "analyze-work" and args.get("kind") == "units", limits=limits)
        except _core_failure_types() as exc:
            if observation is not None:
                observation.reason = _failure_code(exc)
            return self._envelope(name, _status_for_error(exc), getattr(exc, "result", None),
                                  self._safe_error(exc), input_value=args, limits=limits)
        except Exception as exc:
            # Do not return host paths, request data, or tracebacks through MCP.
            return self._envelope(name, "error", None,
                                  f"Internal adapter failure ({type(exc).__name__}); inspect owned state before retry",
                                  input_value=args, limits=limits)
        finally:
            with self.lock:
                self.reserved_bytes -= MAX_ARTIFACT_BYTES
                self.active_calls -= 1
                self.call.admitted = False
                thread = threading.get_ident()
                for artifact_id in [key for key, owner in self.held.items() if owner == thread]:
                    del self.held[artifact_id]

    def inventory(self) -> tuple[int, int, int, int]:
        """`(count, bytes, kept count, kept bytes)` of the stored evidence.

        Kept is what no later call makes room from: the evidence that stays (`_stays`) and the
        newest artifact. The artifact of a call that is still running is not counted as kept: it
        can be given up once that call has ended and a newer result exists.
        """
        with self.lock:
            sizes = [len(item.data) for item in self.artifacts.values()]
            kept = [len(item.data) for item in self.artifacts.values()
                    if self._stays(item) or item.artifact_id == self.newest]
        return len(sizes), sum(sizes), len(kept), sum(kept)

    def _stays(self, artifact: _Artifact) -> bool:
        """Evidence that is never given up.

        That of `prepare`, `execute` and `recover`, which belongs to a run; the newest `status`
        and the newest `verify` of each run; and any read-only evidence filed under the identifier
        of a registered plan.
        """
        if artifact.operation in _RUN_INSPECTION:
            return self.latest.get((artifact.run_id, artifact.operation)) == artifact.artifact_id
        return artifact.operation not in _READ_ONLY_EVIDENCE or artifact.run_id in self.plans

    def _evictable(self, artifact: _Artifact) -> bool:
        """Evidence a later call may make room from: none that stays, not the result that was just
        answered (the newest artifact), and not the artifact of a call that is still running."""
        return not (self._stays(artifact) or artifact.artifact_id == self.newest
                    or artifact.artifact_id in self.held)

    def _store(self, artifact: _Artifact) -> None:
        with self.lock:
            self.artifacts[artifact.artifact_id] = artifact
            self.newest = artifact.artifact_id
            if getattr(self.call, "admitted", False):  # stored by a call that has not returned yet
                self.held[artifact.artifact_id] = threading.get_ident()
            if artifact.operation in _RUN_INSPECTION:
                self.latest[(artifact.run_id, artifact.operation)] = artifact.artifact_id

    def oldest_evictable(self) -> int | None:
        """The order of the oldest artifact `evict_oldest` would remove; None when there is none."""
        with self.lock:
            return next((item.order for item in self.artifacts.values() if self._evictable(item)), None)

    def evictable_count(self) -> int:
        """How many artifacts `evict_oldest` could remove now."""
        with self.lock:
            return sum(map(self._evictable, self.artifacts.values()))

    def evict_oldest(self) -> bool:
        """Remove the oldest evictable artifact and remember its id; False when there is none."""
        with self.lock:
            for artifact in self.artifacts.values():  # insertion order: oldest first
                if self._evictable(artifact):
                    del self.artifacts[artifact.artifact_id]
                    self.expired[artifact.artifact_id] = None
                    while len(self.expired) > MAX_EXPIRED_IDS:
                        del self.expired[next(iter(self.expired))]
                    return True
        return False

    def _admit(self) -> tuple[str, str] | None:
        """Make room for one more call; None when it fits, else the code and text of its refusal.

        Evidence is given up, oldest first: until this call would fit with no other call running,
        and then one artifact more for each call that is running, so that a full inventory still
        serves calls side by side. The bytes that the running calls reserve are not made by
        evicting. When they are missing, or when there are fewer artifacts to give up than running
        calls, nothing more goes and the answer is `admission-busy`: the same call fits when one of
        them has returned.
        """
        def stored() -> int:
            return sum(len(item.data) for item in self.artifacts.values())
        with self.lock:
            if self.active_calls >= MAX_ACTIVE_CALLS:
                return "admission-busy", _CALLS_FULL
            while (len(self.artifacts) >= MAX_INVENTORY_ARTIFACTS
                   or stored() + MAX_ARTIFACT_BYTES > MAX_INVENTORY_BYTES):
                if not self.evict_oldest():
                    # What is left stays, or belongs to a call that is still running.
                    return ("admission-busy", _SPACE_RESERVED) if self.held else ("inventory-full", _INVENTORY_FULL)
            more = len(self.artifacts) + self.active_calls + 1 - MAX_INVENTORY_ARTIFACTS
            if (more > self.evictable_count()
                    or stored() + self.reserved_bytes + MAX_ARTIFACT_BYTES > MAX_INVENTORY_BYTES):
                return "admission-busy", _SPACE_RESERVED
            for _ in range(more):
                self.evict_oldest()
        return None

    def _skill_text(self, text: str) -> str:
        """Guidance text with the analyze skill under the name this surface gives it."""
        return text.replace("agent-braid-analyze", self.analyze_skill)

    def _register_plan(self, plan: dict[str, Any]) -> str | None:
        manifest = plan.get("runtimeManifest")
        if not isinstance(manifest, dict):
            return None
        path = Path(manifest.get("runDirectory", ""))
        try:
            if path.parent.resolve() != self.config.result_parent:
                return None
        except (OSError, TypeError):
            return None
        run_id = "run-" + hashlib.sha256(str(path).encode()).hexdigest()[:20]
        with self.lock:
            self.plans[run_id] = plan
        return run_id

    def _safe_error(self, exc: BaseException) -> str:
        # Exact InvalidAnalysis carries fixed validator messages; subclasses (Git) can carry git stderr or paths.
        # A pointer marks a structural refusal built from fixed text and schema-defined names only.
        if (isinstance(exc, ToolingError) or type(exc) is analysis.InvalidAnalysis
                or getattr(exc, "pointer", None) is not None):
            return str(exc)[:1024]
        if str(exc) in (*git_analysis_env.REFUSALS, git_place.OPEN_DIRECTORY):  # constants, whichever module of the runtime raised them
            return str(exc)
        if isinstance(exc, GitInfrastructureFailure):
            # `category` is a fixed token of the exception class, never text from Git.
            return f"Git observation failed ({exc.category}); no relationship was determined"
        if isinstance(exc, git_adapter.InvalidGitAnalysis):
            unknown = _status_for_error(exc) == "unknown"
            if exc.fixed:  # a constant of the adapter: the reason, with no path and no Git output
                return str(exc)[:1024] + ("; no relationship was determined" if unknown else "")
            if unknown:
                # The text of the exception can hold Git output or a path, so it is not passed on.
                return "Git observation failed; no relationship was determined"
        if isinstance(exc, OSError):
            return "The operation could not complete because an observation was unavailable"
        if isinstance(exc, UnicodeError):
            return "The operation encountered invalid text data"
        return "The bounded operation was refused"

    def _source_limits(self, name: str) -> list[str]:
        """Refuse a tool while the source checkout is not accepted (`git_place`), before it does anything.

        Every call and the status resource pass here, so a tool that is added later is refused too, unless it is named
        in one of two sets. A holding tool makes the same check itself, for each checkout that it reads. A tool for a run
        that was started goes on, and the text returned here is one of the limits of its answer: the user must be able to
        see that run and to finish it. The source cannot change what it answers or does: the plan is made again from
        the source, and any difference from the one that the caller sent is a refusal.
        """
        if name in _HOLDING_TOOLS:
            return []
        try:
            git_place.place(self.config.source_root, configured=True)
        except git_place.Elsewhere as exc:
            if name not in _STARTED_RUN_TOOLS:
                with _refusing_other_git_data("/plan/runtimeManifest/request/repository"):
                    raise
            return [f"The source checkout is no longer accepted: {exc}. Only a run that was started can be inspected or "
                    "finished; finish it before you move the checkout. `agent-braid plugin doctor` names the place"]
        return []

    def _from_held_source(self, request: Any, cancelled: threading.Event, work) -> Any:
        """The check of `analyze-work` for `analyze` and `prepare`; the runtime refuses a request without a repository."""
        repository = request.get("repository") if isinstance(request, dict) else None
        if not isinstance(repository, str):
            return work()
        if not _permitted_path(repository, {self.config.source_root}):
            raise _path_refusal("/repository", _REPOSITORY_FORM)
        with tempfile.TemporaryDirectory(prefix="agent-braid-analysis-") as scratch:
            budget = GitCommandBudget(temp_root=Path(scratch), wall_seconds=GIT_WALL_SECONDS, cancel_event=cancelled)
            return _from_held_checkouts([(repository, "/repository")], budget, work)

    def _analyze_work(self, args: Any, cancelled: threading.Event | None = None) -> dict[str, Any]:
        if not isinstance(args, dict) or set(args) != {"kind", "request"}:
            raise ToolingError("analyze-work requires exactly kind and request", code="arguments-invalid")
        kind, request = args["kind"], args["request"]
        if kind == "units":
            # SPEC-069 REQ-006. units refuses first so its bound refusals name a pointer; the shared
            # adapter bounds then cover the declaration and the constructed records (A7). The scope
            # is derived from the configured source root, as the plugin derives workspaceId (A4).
            built = units.construct(request, units.workspace_scope(self.config.source_root))
            _validate_operation_bounds(request)
            _validate_operation_bounds(built["constructedRequest"])
            self.call.constructed = built["constructedRequest"]
            if _units_disjoint(built["constructedRequest"]["operations"]):
                # SPEC-079 REQ-001/OD-A: units records partial coverage, so disjoint work can only come
                # back unknown. Refuse and hand back the constructed AIM envelope instead of a misleading ok.
                raise _UnitsRedirect(self._skill_text(_UNITS_REDIRECT), built)
            report = analysis.analyze(built["constructedRequest"])
            return self._advised({"report": report, **built}, kind, built["constructedRequest"])
        _validate_operation_bounds(request)
        if kind == "aim":
            for mark, other in (("unitsRequestVersion", "units"), ("gitAnalysisRequestVersion", "git")):
                if isinstance(request, dict) and mark in request and "aimVersion" not in request:
                    # The request of another kind: named by a member that only that kind has, never by a value.
                    raise analysis.InvalidAnalysis(
                        f"the request has the form of kind {other}", pointer="",
                        expected=f"kind {other} for this request, or for kind aim " + analysis.AIM_FORMS)
            report = analysis.analyze(request)
            return self._advised({"report": report,
                                  "provenance": {"source": "AIM input", "executionAuthorization": False}},
                                 kind, request)
        if kind != "git":
            raise ToolingError("Unsupported analysis kind; expected kind to be one of "
                               + ", ".join(analyze_work_schema.KINDS), code="arguments-invalid")
        if not isinstance(request, dict):
            raise analysis.InvalidAnalysis("Git analysis request shape is invalid", pointer="", expected="an object")
        analysis.exact_keys(request, {"gitAnalysisRequestVersion", "repository", "baseRevision", "operations"},
                            "Git analysis request shape is invalid", "")
        _require_git_structure(request)
        # One refusal for a missing path and for an existing path outside the roots: the
        # answer must not reveal whether a host path exists (SPEC-069 REQ-007).
        roots = set(self.config.worktree_roots)
        if not _permitted_path(request["repository"], {self.config.source_root}):
            raise _path_refusal("/repository", _REPOSITORY_FORM)
        for index, operation in enumerate(request["operations"]):
            source = operation["source"]
            if source.get("kind") == "worktree" and not _permitted_path(source["path"], roots):
                if _registered_and_gone(source["path"], roots | set(self.config.stale_worktree_roots)):
                    raise analysis.InvalidAnalysis(_WORKTREE_GONE, pointer=f"/operations/{index}/source/path",
                                                   expected=_WORKTREE_GONE_FORM)
                raise _path_refusal(f"/operations/{index}/source/path", _WORKTREE_FORM)
        named = [(request["repository"], "/repository")]
        named += [(operation["source"]["path"], f"/operations/{index}/source/path")
                  for index, operation in enumerate(request["operations"]) if operation["source"].get("kind") == "worktree"]
        # Analysis only, so a base that moved on is accepted and every pair is also merged as text:
        # the report and the provenance then carry textualMerge, mergeBase and baseTextualMerge.
        # The budget carries the cancellation of this call to every Git command.
        with (tempfile.TemporaryDirectory(prefix="agent-braid-analysis-") as scratch,
              git_analysis_env.temporary_below(Path(scratch))):
            measured = Path(scratch) / "measured"  # apart from the copy of an index, which has its own limit
            measured.mkdir()
            budget = GitCommandBudget(temp_root=measured, wall_seconds=GIT_WALL_SECONDS,
                                      max_commands=GIT_MAX_COMMANDS, max_output_bytes=GIT_MAX_OUTPUT_BYTES,
                                      cancel_event=cancelled)
            report, provenance = _from_held_checkouts(named, budget, partial(
                git_adapter.analyze_git_with_provenance, request, budget=budget, allow_moved_base=True,
                textual_merge=True, ask_place=False))  # each one is held and was asked above
        return self._advised({"report": report, "provenance": provenance}, kind, request)

    def _advised(self, value: dict[str, Any], kind: str, request: Any) -> dict[str, Any]:
        """SPEC-066 active `advise`: add per-pair DP-1 rule advice beside the report.

        Only in effective advise (valid owner go). Never alters the report or any classification;
        a failure omits the advice and is counted, never failing the analysis.
        """
        if self.config.system_one != "advise":
            return value
        try:
            from . import system_one_shadow
            return {**value, "systemOneAdvice": system_one_shadow.advise_report(value["report"], kind, request)}
        except Exception:
            from . import system_one_shadow
            system_one_shadow.note_refusal("internal-error")
            return value

    def _envelope(self, operation: str, status: str, value: Any,
                  error: str | None = None, *, input_value: Any = None,
                  plan_override: dict[str, Any] | None = None, units: bool = False,
                  limits: list[str] | None = None) -> dict[str, Any]:
        run_id = uuid.uuid4().hex
        result_value = value
        whole_reference = None  # set for a units result, which is held under the delivered limit
        evidence_refs: list[dict[str, Any]] = []
        plan = (value if isinstance(value, dict) and isinstance(value.get("runtimeManifest"), dict)
                else plan_override)
        if plan is not None:
            registered = self._register_plan(plan)
            if registered is not None:
                run_id = registered
        if status == "ok" and value is not None:
            _check_depth(value)
            raw = _json_bytes(value)
            if len(raw) > MAX_ARTIFACT_BYTES:
                if operation in {"execute", "recover"} and plan is not None:
                    # The core may already have crossed an effect boundary. Do
                    # not imply success or invite replay when its full outcome
                    # cannot be retained; point to the existing run for inspection.
                    status = "unknown"
                    error = ("Core outcome exceeds the 8 MiB evidence limit; inspect the existing run "
                             "with status and verify before deciding whether recovery is needed")
                    result_value = {"resultUnavailable": True, "runId": run_id,
                                    "reason": error, "retryGuidance": "Do not replay; inspect the existing run"}
                else:
                    status = "refused"
                    error = "Core result exceeds the 8 MiB evidence limit; no complete result is returned"
                    result_value = None
            else:
                artifact_id = "ev-" + uuid.uuid4().hex
                artifact = _Artifact(artifact_id, run_id, raw, "application/json",
                                     _digest_bytes(raw), len(raw), operation, next(_artifact_order))
                self._store(artifact)
                evidence_refs.append({"artifactId": artifact_id,
                                      "uri": self._base_uri(run_id, artifact_id),
                                      "sha256": artifact.expected_digest, "sizeBytes": artifact.expected_size})
                if units and isinstance(value, dict) and "constructedRequest" in value:
                    # The report is what the caller reads. The constructed request stays whole in the
                    # artifact and the result always carries a reference to it in its place.
                    whole_reference = self._artifact_reference(artifact)
                    result_value = {**value, "constructedRequest": whole_reference}
                elif len(raw) > INLINE_RESULT_BYTES:
                    result_value = self._artifact_reference(artifact)
        envelope = {
            "schemaVersion": SCHEMA_VERSION,
            "operation": operation,
            "status": status,
            "summary": _summary(operation, status, value, error,
                                _pair_counts(value) if units and status == "ok" else None),
            "result": result_value,
            "evidenceRefs": evidence_refs,
            "limits": ["Bounded local stdio adapter; no new execution authority",
                       "Result is complete inline or must be reconstructed and hash-verified", *(limits or ())],
            "provenance": {"candidateVersion": __version__,
                           "runtimePolicyVersion": runtime_policy.VERSION,
                           "schemaVersion": SCHEMA_VERSION,
                           "observationContract": "Existing Agent Braid core and bounded local roots",
                           "sourceIdentity": "sha256:" + hashlib.sha256(
                               str(self.config.source_root).encode("utf-8")).hexdigest(),
                           "inputDigest": _digest_bytes(_json_bytes({"operation": operation,
                                                                    "input": input_value})) if input_value is not None else None,
                           "executionAuthorization": False if operation in {"analyze-work", "analyze"} else None},
        }
        if whole_reference is not None and _delivered_bytes(envelope) > INLINE_RESULT_BYTES - REPLY_MARGIN_BYTES:
            envelope["result"] = whole_reference  # the report does not fit either: the whole result is a reference
        return envelope

    @staticmethod
    def _base_uri(run_id: str, artifact_id: str) -> str:
        return f"agent-braid://runs/{quote(run_id, safe='')}/evidence/{quote(artifact_id, safe='')}"

    def _artifact_reference(self, artifact: _Artifact) -> dict[str, Any]:
        return {"type": "evidence-artifact-reference", "artifactId": artifact.artifact_id,
                "uri": self._base_uri(artifact.run_id, artifact.artifact_id),
                "sha256": artifact.expected_digest, "sizeBytes": artifact.expected_size,
                "mediaType": artifact.media_type}

    def capabilities(self) -> dict[str, Any]:
        return {"schemaVersion": SURFACE_VERSION, "envelopeSchemaVersion": SCHEMA_VERSION,
                "tools": list(self.tools),
                "resources": ["agent-braid://capabilities", "agent-braid://runs/{id}/status",
                              "agent-braid://runs/{id}/evidence/{artifact}"],
                "prompts": [prompt.name for prompt in _PROMPTS if prompt.replaced_by is None],
                "deprecatedPrompts": [{"name": prompt.name, "replacedBy": prompt.replaced_by,
                                       "removedIn": _ALIAS_REMOVED_IN}
                                      for prompt in _PROMPTS if prompt.replaced_by is not None],
                "mode": "runtime-enabled" if self.config.runtime_enabled else "analysis-only",
                "limits": {"inputBytes": MAX_FRAME_BYTES, "depth": MAX_INPUT_DEPTH,
                           "inlineResultBytes": INLINE_RESULT_BYTES,
                           "artifactBytes": MAX_ARTIFACT_BYTES, "chunkBytes": CHUNK_BYTES}}

    def read_resource(self, uri: str, cancelled: threading.Event | None = None) -> tuple[str, str]:
        if not isinstance(uri, str):
            raise ToolingError("Resource selector must be a bounded URI")
        try:
            encoded_uri = uri.encode("utf-8", "strict")
        except UnicodeError as exc:
            raise ToolingError("Resource selector must be valid UTF-8") from exc
        if len(encoded_uri) > 1024:
            raise ToolingError("Resource selector exceeds the bounded URI limit")
        def response(mime: str, body: bytes) -> tuple[str, str]:
            if len(body) > MAX_RESOURCE_RESPONSE_BYTES:
                raise ToolingError("Resource response exceeds its 256 KiB limit")
            return mime, body.decode("utf-8")

        if uri == "agent-braid://capabilities":
            return response("application/json", _json_bytes(self.capabilities()))
        try:
            parsed = urlsplit(uri)
        except ValueError as exc:
            raise ToolingError("Malformed resource URI") from exc
        parts = parsed.path.strip("/").split("/")
        if parsed.scheme != "agent-braid" or parsed.netloc != "runs" or parsed.query or parsed.fragment:
            raise ToolingError("Unknown resource")
        if len(parts) == 2 and parts[1] == "status":
            run_id = unquote(parts[0])
            with self.lock:
                plan = self.plans.get(run_id)
            if plan is None:
                raise ToolingError("Owned run is unavailable")
            if self.config.runtime_enabled:
                assert self.runtime is not None
                limits = self._source_limits("status")
                status = self.runtime.invoke("status", {"plan": plan}, cancelled or threading.Event())
                if limits:
                    status = {**status, "limits": limits}
            else:
                status = {"status": "unknown", "planPrepared": True, "runObserved": False,
                          "planDigest": plan.get("planDigest"), "executionAuthorization": False,
                          "limits": ["Runtime inspection is not configured for this server"]}
            return response("application/json", _json_bytes({"runId": run_id, "status": status}))
        if len(parts) == 3 and parts[1] == "evidence":
            artifact = self._owned_artifact(unquote(parts[0]), unquote(parts[2]))
            manifest = {"artifactId": artifact.artifact_id, "sha256": artifact.expected_digest,
                        "sizeBytes": artifact.expected_size, "mediaType": artifact.media_type,
                        "chunkSizeBytes": CHUNK_BYTES,
                        "firstChunkUri": self._chunk_uri(artifact, 0) if artifact.data else None}
            body = _json_bytes(manifest)
            if len(body) > 16 * 1024:
                raise ToolingError("Evidence manifest exceeds its response limit")
            return response("application/json", body)
        if len(parts) == 7 and parts[1] == "evidence" and parts[3] == "chunks":
            run_id, artifact_id = unquote(parts[0]), unquote(parts[2])
            digest, offset_text, length_text = parts[4:7]
            if not _HASH.fullmatch(digest) or not _UINT.fullmatch(offset_text) or not _UINT.fullmatch(length_text):
                raise ToolingError("Invalid chunk selector")
            if len(offset_text) > 8 or len(length_text) > 6:
                raise ToolingError("Chunk selector exceeds the artifact bounds")
            offset, length = int(offset_text), int(length_text)
            artifact = self._owned_artifact(run_id, artifact_id)
            raw = artifact.data
            if digest != artifact.expected_digest or offset < 0 or offset >= len(raw) or not 1 <= length <= CHUNK_BYTES or offset + length > len(raw):
                raise ToolingError("Chunk selector is stale or out of range")
            chunk = raw[offset:offset + length]
            next_offset = offset + length
            payload = {"artifactId": artifact_id, "artifactSha256": artifact.expected_digest,
                       "chunkSha256": _digest_bytes(chunk), "offset": offset,
                       "length": len(chunk), "totalBytes": len(raw), "encoding": "base64",
                       "data": base64.b64encode(chunk).decode("ascii"),
                       "nextChunkUri": self._chunk_uri(artifact, next_offset) if next_offset < len(raw) else None}
            body = _json_bytes(payload)
            if len(body) > MAX_RESOURCE_RESPONSE_BYTES:
                raise ToolingError("Chunk response exceeds its 256 KiB limit")
            return response("application/json", body)
        raise ToolingError("Unknown resource")

    @staticmethod
    def _chunk_uri(artifact: _Artifact, offset: int) -> str:
        if offset >= len(artifact.data):
            raise ToolingError("Chunk offset is outside the artifact")
        length = min(CHUNK_BYTES, len(artifact.data) - offset)
        return (f"agent-braid://runs/{quote(artifact.run_id, safe='')}/evidence/"
                f"{quote(artifact.artifact_id, safe='')}/chunks/{artifact.expected_digest}/{offset}/{length}")

    def _owned_artifact(self, run_id: str, artifact_id: str) -> _Artifact:
        with self.lock:
            artifact = self.artifacts.get(artifact_id)
            expired = artifact is None and artifact_id in self.expired
        if expired:
            raise ToolingError(_EXPIRED)
        if (artifact is None or artifact.run_id != run_id
                or len(artifact.data) != artifact.expected_size
                or artifact.expected_size > MAX_ARTIFACT_BYTES):
            raise ToolingError("Owned evidence artifact is missing or stale")
        if (not _HASH.fullmatch(artifact.expected_digest)
                or _digest_bytes(artifact.data) != artifact.expected_digest):
            raise ToolingError("Owned evidence artifact is corrupt or stale")
        return artifact


@dataclass(frozen=True)
class _Prompt:
    name: str
    text: str
    replaced_by: str | None = None  # set only for a deprecated alias


_ANALYZE_TEXT = "Analyze the supplied bounded AIM or Git work request. Explain conflicts, conditions, unknown coverage, evidence and limits. Do not infer execution authority."
_PLAN_TEXT = "Use Agent Braid analysis and preparation to inspect dependencies and the exact bounded plan. Explain what requires existing operator authorization. Never request or create a grant through a tool."
_EVIDENCE_TEXT = "Retrieve only the referenced owned evidence. Reconstruct bytes from the manifest and chunk chain, verify every chunk and the complete SHA-256 and length before parsing or comparison."

# One ordered registry: both prompt handlers derive from it, so texts cannot drift.
_PROMPTS = (
    _Prompt("analyze", _ANALYZE_TEXT),
    _Prompt("plan", _PLAN_TEXT),
    _Prompt("evidence", _EVIDENCE_TEXT),
    # Deprecated aliases of the v0.1 names; same text, listed after the canonical names (SPEC-060 section 4).
    _Prompt("agent-braid-analyze", _ANALYZE_TEXT, "analyze"),
    _Prompt("agent-braid-plan", _PLAN_TEXT, "plan"),
    _Prompt("agent-braid-evidence", _EVIDENCE_TEXT, "evidence"),
)
_ALIAS_REMOVED_IN = "agent-braid-tooling/v0.3"
_PROMPT_GET_DESCRIPTION = "Read-only bounded workflow guidance"


def _prompt_listing() -> list[tuple[str, str]]:
    return [(prompt.name, prompt.text if prompt.replaced_by is None else
             f"[Deprecated alias of `{prompt.replaced_by}`; removed in {_ALIAS_REMOVED_IN}] {prompt.text}")
            for prompt in _PROMPTS]


def _prompt_get(name: str) -> tuple[str, str]:
    for prompt in _PROMPTS:
        if prompt.name == name:
            if prompt.replaced_by is None:
                return _PROMPT_GET_DESCRIPTION, prompt.text
            return (f"Deprecated alias of `{prompt.replaced_by}`; removed in {_ALIAS_REMOVED_IN}. "
                    f"{_PROMPT_GET_DESCRIPTION}", prompt.text)
    raise ToolingError("Unknown prompt")


# SPEC-079 REQ-003: both deliveries lead with the kind choice and the disjoint units refusal.
_UNITS_SENTENCE = "Parallel/overlap: aim; units can't show independence, refused if disjoint."
_ANALYZE_WORK_REQUEST_HELP = (
    _UNITS_SENTENCE + " "
    "kind=aim: request is an AIM envelope {analysisInputVersion: \"0.1.0-alpha\", "
    "source: {kind: \"aim\", description}, operations: [AIM 0.2.0-draft record, ...]}; "
    "each record needs aimVersion, instanceId, attemptId, definition {id, digest}, inputDigest, "
    "dependencies, readVersions, effects {declared [{kind, resource}], inferred, observed, coverage} "
    "and evidence. The agent-braid-analyze skill has a complete copyable example. "
    "kind=git: request is {gitAnalysisRequestVersion, repository, baseRevision, operations}."
)
# The per-kind arm states the shapes in the schema, so its prose only points at it (D12 size cap: it sits
# at ~1,499 of 1,500 tokens; the schema enforces one evidence item, so the prose no longer repeats it).
# It does choose the kind, because the dev-set transcripts show hosts picking `units` and then
# being told `unknown` for work they were asked to compare for parallelism (SPEC-069 T008).
_ANALYZE_WORK_SCHEMA_HELP = (
    _UNITS_SENTENCE + " Digests: any sha256:<64 hex>, e.g. task-text hash; coverage complete if files named. "
    "git: branches, distinct attemptIds. Example: skill agent-braid-analyze."
)
# SPEC-079 REQ-004: hosts asked about parallel work called `analyze` instead (SPEC-078 v3-test, 46/300).
_ANALYZE_HELP = ("It takes a plan-level request, not an analysis input, and does not compare proposed work for "
                 "parallelism or overlap; for parallel or overlap questions use analyze-work.")


def _analyze_work_input_schema(delivery: str) -> dict[str, Any]:
    """The analyze-work inputSchema for a D9 arm (SPEC-069 REQ-005); a fresh object on every call.

    ``per-kind`` declares the compact schemas generated from the published ones under
    ``properties.request`` with their shared ``$defs``; ``description-only`` is the interim
    definition (alpha.7 plus PR #1099) with ``kind`` extended to every supported kind. The top level
    stays a plain object either way (A1).
    """
    kind = {"enum": list(analyze_work_schema.KINDS)}
    if delivery == "description-only":
        request = {"oneOf": [{"type": "object"}, {"type": "array"}], "description": _ANALYZE_WORK_REQUEST_HELP}
        return {"type": "object", "additionalProperties": False,
                "properties": {"kind": kind, "request": request}, "required": ["kind", "request"]}
    if delivery != "per-kind":
        raise ValueError(f"Unknown analyze-work schema delivery {delivery!r}")
    compact = json.loads(analyze_work_schema.SCHEMAS)
    return {"type": "object", "additionalProperties": False,
            "properties": {"kind": kind, "request": compact["request"]}, "required": ["kind", "request"],
            "$defs": compact["$defs"]}


def _tool_definitions(service: ToolingService, types: Any, delivery: str | None = None) -> list[Any]:
    definitions = []
    delivery = delivery or analyze_work_schema.DELIVERY
    for name in service.tools:
        if name == "analyze-work":
            schema = _analyze_work_input_schema(delivery)
        elif name in {"analyze", "prepare"}:
            request = {"type": "object"}
            props = {"request": request}
            required = ["request"]
            if name == "prepare":
                props.update({"runDirectory": {"type": "string"},
                              "mode": {"enum": ["serial", "parallel"]}})
                required.append("runDirectory")
            schema = {"type": "object", "additionalProperties": False,
                      "properties": props, "required": required}
        else:
            props = {"plan": {"type": "object"}}
            required = ["plan"]
            if name in {"execute", "recover"}:
                props["grantId"] = {"type": "string"}
                required.append("grantId")
            if name == "recover":
                props["action"] = {"enum": ["resume", "abort"]}
                required.append("action")
            schema = {"type": "object", "additionalProperties": False,
                      "properties": props, "required": required}
        description = f"Bounded Agent Braid {name}; host permissions and annotations do not grant runtime authority."
        if name == "analyze-work":
            # The interim definition of the ablation arm keeps its bytes; the served one names the
            # analyze skill as this surface packages it.
            help_text = (_ANALYZE_WORK_REQUEST_HELP if delivery == "description-only"
                         else service._skill_text(_ANALYZE_WORK_SCHEMA_HELP))
            description = f"{description} {help_text}"
        elif name == "analyze":
            description = f"{description} {_ANALYZE_HELP}"
        definitions.append(types.Tool(
            name=name, description=description,
            inputSchema=schema, outputSchema={"type": "object", "properties": {
                "schemaVersion": {"const": SCHEMA_VERSION},
                "operation": {"type": "string"},
                "status": {"enum": ["ok", "refused", "unknown", "error"]},
                "summary": {"type": "string"}, "result": {},
                "evidenceRefs": {"type": "array"}, "limits": {"type": "array"},
                "provenance": {"type": "object"}},
                "required": ["schemaVersion", "operation", "status", "summary", "result", "evidenceRefs", "limits", "provenance"]},
            annotations=types.ToolAnnotations(readOnlyHint=name not in {"execute", "recover"},
                                               destructiveHint=name == "recover", openWorldHint=False)))
    return definitions


def create_server(config: ToolingConfig) -> Any:
    """Create the optional SDK server; importing the SDK remains lazy."""
    try:
        from importlib.metadata import PackageNotFoundError, version
        try:
            installed_version = version("mcp")
        except PackageNotFoundError as exc:
            raise RuntimeError(
                "Install Agent Braid with the optional 'tooling' extra (mcp==2.3.0) to serve MCP"
            ) from exc
        if installed_version != "2.3.0":
            raise RuntimeError(
                f"Unsupported MCP SDK version {installed_version!r}; install the pinned optional 'tooling' extra (mcp==2.3.0)"
            )
        from mcp.server import Server
        import mcp.types as types
    except RuntimeError:
        raise
    except ImportError as exc:
        raise RuntimeError("Install Agent Braid with the optional 'tooling' extra (mcp==2.3.0) to serve MCP") from exc
    service = ToolingService(config)

    async def list_tools(_ctx: Any, _params: Any) -> Any:
        return types.ListToolsResult(tools=_tool_definitions(service, types))

    async def call_tool(ctx: Any, params: Any) -> Any:
        name = params.name
        args = params.arguments or {}
        # Tool-name/shape failures are protocol errors. Bounded, well-shaped
        # requests that core rejects are returned as explicit refusal envelopes.
        if name not in service.tools:
            raise ToolingError("Tool is unavailable in the configured capability mode")
        _validate_call_shape(name, args)
        event = threading.Event()
        worker = asyncio.create_task(asyncio.to_thread(service.invoke, name, args, event))
        try:
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                envelope = await asyncio.shield(worker)
        except BaseException:
            # Do not abandon a running effectful thread; runtime checkpoints
            # and exact grants remain in control until the worker settles.
            await _settle_cancelled_worker(worker, event)
            raise
        content = _json_bytes(envelope).decode("utf-8")
        return types.CallToolResult(content=[types.TextContent(text=content)],
                                    structuredContent=envelope,
                                    isError=envelope["status"] in {"refused", "error"})

    async def list_resources(_ctx: Any, _params: Any) -> Any:
        resources = [types.Resource(name="capabilities", uri="agent-braid://capabilities",
                                    mimeType="application/json", description="Configured bounded capabilities")]
        with service.lock:
            run_ids = sorted(service.plans)
            artifacts = list(service.artifacts.values())
        for run_id in run_ids:
            resources.append(types.Resource(name=f"run-{run_id}-status",
                uri=f"agent-braid://runs/{quote(run_id, safe='')}/status", mimeType="application/json"))
        for artifact in artifacts:
            resources.append(types.Resource(name=f"evidence-{artifact.artifact_id}",
                uri=service._base_uri(artifact.run_id, artifact.artifact_id), mimeType="application/json"))
        return types.ListResourcesResult(resources=resources)

    async def read_resource(_ctx: Any, params: Any) -> Any:
        mime, value = await _read_resource_bounded(service, str(params.uri))
        return types.ReadResourceResult(contents=[types.TextResourceContents(uri=str(params.uri),
                                                                               mimeType=mime, text=value)])

    async def list_prompts(_ctx: Any, _params: Any) -> Any:
        prompts = [types.Prompt(name=name, description=description)
                   for name, description in _prompt_listing()]
        return types.ListPromptsResult(prompts=prompts)

    async def get_prompt(_ctx: Any, params: Any) -> Any:
        description, text = _prompt_get(params.name)
        arguments = params.arguments or {}
        if len(_json_bytes(arguments)) > 16 * 1024:
            raise ToolingError("Prompt arguments exceed the bounded limit")
        return types.GetPromptResult(description=description,
            messages=[types.PromptMessage(role="user", content=types.TextContent(text=text))])

    server = Server("agent-braid-tooling", version=__version__,
                    instructions="Bounded local analysis and explicitly configured private runtime.",
                    on_list_tools=list_tools, on_call_tool=call_tool,
                    on_list_resources=list_resources, on_read_resource=read_resource,
                    on_list_prompts=list_prompts, on_get_prompt=get_prompt)
    answer_refused_frames(server, types)
    return server


async def _read_resource_bounded(service: ToolingService, uri: str) -> tuple[str, str]:
    """Read resources off-loop and do not abandon a cancellable status inspection."""
    event = threading.Event()
    worker = asyncio.create_task(asyncio.to_thread(service.read_resource, uri, event))
    try:
        async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
            return await asyncio.shield(worker)
    except BaseException:
        await _settle_cancelled_worker(worker, event)
        raise


def drop_opentelemetry_variables() -> None:
    """Every stdio server calls this before it imports the SDK.

    The SDK reads these variables on import, and a value it cannot load ends the server. Agent Braid uses none.
    """
    for name in [name for name in os.environ if name.startswith("OTEL_")]:
        del os.environ[name]


async def serve_stdio(config: ToolingConfig, stdin: Any = None, stdout: Any = None) -> None:
    """Serve MCP over stdio with bounded input.

    An injected ``stdin`` must be a synchronous binary or text stream exposing
    ``readline(size)``. It is wrapped in the async iterator expected by the SDK;
    arbitrary AnyIO async file objects are not accepted by this entry point.
    """
    drop_opentelemetry_variables()
    try:
        import anyio
        from mcp.server.stdio import stdio_server
    except ImportError as exc:
        raise RuntimeError("Install Agent Braid with the optional 'tooling' extra (mcp==2.3.0) to serve MCP") from exc
    # Import now what calls import later: an update can delete the directory this server runs from.
    if config.telemetry == "local":
        from . import tooling_telemetry  # noqa: F401
    if config.system_one != "off":
        from . import system_one_shadow  # noqa: F401
    server = create_server(config)
    default_stdin = getattr(sys.stdin, "buffer", sys.stdin)
    bounded_stdin = _BoundedInput(stdin if stdin is not None else default_stdin)
    async with stdio_server(stdin=bounded_stdin, stdout=stdout) as (reader, writer):
        bounded_stdin.output = writer
        await server.run(reader, writer, server.create_initialization_options())


# A frame this server does not pass on is answered through the SDK, which is the only writer of
# the output: the frame is replaced by a request with the same id for this method, whose handler
# (`answer_refused_frames`) answers "Invalid Request" with the cause.
REFUSED_FRAME_METHOD = "agent-braid/refused-frame"
INVALID_REQUEST = -32600  # JSON-RPC 2.0
_FRAME_REFUSALS = {
    "frame-too-deep": "its JSON is nested deeper than this server accepts",
    "frame-duplicate-member": "one of its JSON objects repeats a member name",
    "frame-non-finite-number": "one of its numbers is not finite",
    "frame-too-large": "it is larger than the 1 MiB frame limit",
    "frame-malformed": "it is not a valid JSON-RPC request",
}
_ID = rb'(-?(?:0|[1-9][0-9]{0,14})|"[^"\\\x00-\x1f]{0,128}")'
# The id of a frame too large to parse, where clients write it: first, after `jsonrpc`, or last.
_ID_FIRST = re.compile(rb'^\s*\{\s*(?:"jsonrpc"\s*:\s*"2\.0"\s*,\s*)?"id"\s*:\s*' + _ID + rb'\s*,')
_ID_LAST = re.compile(rb',\s*"id"\s*:\s*' + _ID + rb'\s*\}\s*$')
# A response too large to parse: `result` or `error` is its first member after `jsonrpc` and `id`.
_RESPONSE_HEAD = re.compile(rb'^\s*\{\s*(?:"(?:jsonrpc|id)"\s*:\s*(?:"[^"\\]*"|-?[0-9]+)\s*,\s*){0,2}'
                            rb'"(?:result|error)"\s*:')
_TAIL_BYTES = 512


def _refusal(types: Any, cause: str) -> Any:
    return types.ErrorData(code=INVALID_REQUEST, data=cause,
                           message=f"Invalid Request: the frame was not served because {_FRAME_REFUSALS[cause]}")


def answer_refused_frames(server: Any, types: Any) -> None:
    """Give `server` the handler that answers the requests `_refused_frame` writes.

    The reply is the error "Invalid Request" for the id of the refused frame, with the cause in
    `data` and in the message. Before the handshake the SDK answers "Invalid request parameters".
    """
    class RefusedFrame(types.RequestParams):
        cause: str = ""

    async def refused(_ctx: Any, params: Any) -> Any:
        return _refusal(types, params.cause if params.cause in _FRAME_REFUSALS else "frame-malformed")

    server.add_request_handler(REFUSED_FRAME_METHOD, RefusedFrame, refused)


def _reply_id(value: Any) -> int | str | None:
    """`value` when it is an id this server can echo: a bounded integer or a short printable string."""
    if type(value) is int and abs(value) < 2 ** 53:
        return value
    if type(value) is str and len(value) <= 128 and value.isprintable():
        return value
    return None


def _frame_id(raw: bytes) -> int | str | None:
    """The id of a request frame that this server can echo."""
    return _reply_id(_request_id(raw))


def _null_id_reply(raw: bytes) -> bool:
    """Whether a refused frame is a request whose id is no Unicode text: half of a surrogate pair.

    No JSON text in UTF-8 can carry that id back, so its reply has the id `null`, which JSON-RPC 2.0
    keeps for a request whose id could not be read.
    """
    identifier = _request_id(raw)
    if not isinstance(identifier, str):
        return False
    try:
        identifier.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _request_id(raw: bytes) -> Any:
    """The id, as it was written, of a frame that is JSON and has one `id` and one `method` at its top level."""
    class Members(list):
        pass
    try:
        # An integer with more digits than Python reads must not hide the id; no id that can be echoed is that long.
        value = json.loads(raw.decode("utf-8", "surrogatepass"), object_pairs_hook=Members,
                           parse_int=lambda digits: int(digits) if len(digits) < 32 else None)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if not isinstance(value, Members):
        return None
    identifiers = [item for key, item in value if key == "id"]
    methods = [item for key, item in value if key == "method"]
    if len(identifiers) != 1 or len(methods) != 1 or not isinstance(methods[0], str):
        return None  # a response or a notification gets no reply
    return identifiers[0]


def _oversize_id(head: bytes, tail: bytes) -> int | str | None:
    """The id of a request frame over the size limit, read from its first or its last bytes only.

    None for a frame that starts as a response does: a response gets no reply.
    """
    if _RESPONSE_HEAD.search(head):
        return None
    match = _ID_FIRST.search(head) or _ID_LAST.search(tail)
    if match is None:
        return None
    try:
        return _reply_id(json.loads(match.group(1)))
    except (ValueError, UnicodeError):
        return None


def _refused_frame(identifier: int | str | None, cause: str) -> str:
    """The line the SDK gets in place of a refused frame: a reply for `identifier`, or a parse error."""
    if identifier is None:
        return "{\n"
    return json.dumps({"jsonrpc": "2.0", "id": identifier, "method": REFUSED_FRAME_METHOD,
                       "params": {"cause": cause}}) + "\n"


class _BoundedInput:
    """Async text iterator that caps each raw JSON-RPC line before SDK parsing.

    A line this iterator refuses never reaches a handler. When the id of the request can be read,
    the client gets an error reply for it (`_refused_frame`); otherwise the SDK gets one malformed
    frame, which it drops. A line that is not UTF-8, or that writes a lone surrogate as an escape,
    is refused that way too: the SDK would drop it without a reply. When the id itself is such text, the
    reply has the id `null`. A line over `MAX_FRAME_BYTES` is read up to its newline and dropped, so
    the next line is served; past `MAX_DRAIN_BYTES` the input is closed.
    """

    def __init__(self, stream: Any):
        self.stream = stream
        self.closed = False
        self.output: Any = None  # the writer of the SDK, for a reply with no id (`_null_id_reply`)
        self._undecoded = b""

    def __aiter__(self) -> "_BoundedInput":
        return self

    async def __anext__(self) -> str:
        line = await asyncio.to_thread(self._read_line)
        if line is None:
            raise StopAsyncIteration
        try:
            raw = line.encode("utf-8")
        except UnicodeError:
            return "{\n"
        try:
            _scan_depth(raw)
            _validate_wire_json(raw)
        except ToolingError as exc:
            if self.output is not None and _null_id_reply(self._undecoded or raw):
                await self._refuse_with_no_id()
            # No tool handler sees this line. The SDK owns the JSON-RPC response.
            return _refused_frame(_frame_id(raw), exc.code)
        return line

    async def _refuse_with_no_id(self) -> None:
        import mcp_types as types
        from mcp.shared.message import SessionMessage
        await self.output.send(SessionMessage(types.JSONRPCError(jsonrpc="2.0", id=None, error=_refusal(types, "frame-malformed"))))

    def _read(self, size: int) -> bytes:
        """The next part of the current line. Text that is not UTF-8 gives bytes that do not decode."""
        part = self.stream.readline(size)
        return part.encode("utf-8", "surrogatepass") if isinstance(part, str) else part

    def _read_line(self) -> str | None:
        if self.closed:
            return None
        self._undecoded = b""
        pieces: list[bytes] = []
        total = 0
        while True:
            part = self._read(min(8192, MAX_FRAME_BYTES + 1 - total))
            if not part:
                if not pieces:
                    return None
                break
            total += len(part)
            pieces.append(part)
            if total > MAX_FRAME_BYTES:
                return self._drain(b"".join(pieces), total)
            if part.endswith(b"\n"):
                break
        raw = b"".join(pieces)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            self._undecoded = raw
            # Not UTF-8, a lone surrogate among it: the id is read from the bytes, as for an oversize frame.
            return _refused_frame(_oversize_id(raw[:_TAIL_BYTES], raw[-_TAIL_BYTES:]), "frame-malformed")

    def _drain(self, head: bytes, total: int) -> str:
        """Read the rest of an oversize line without keeping it, and answer its request."""
        tail = head[-_TAIL_BYTES:]
        while not tail.endswith(b"\n"):
            if total > MAX_DRAIN_BYTES:
                # The peer stream is not drained without bound: close after one malformed frame.
                self.closed = True
                return "{\n"
            part = self._read(64 * 1024)
            if not part:  # the input ended inside the frame
                return "{\n"
            total += len(part)
            tail = (tail + part)[-_TAIL_BYTES:]
        return _refused_frame(_oversize_id(head[:_TAIL_BYTES], tail), "frame-too-large")


def _scan_depth(raw: bytes) -> None:
    depth = 0
    in_string = False
    escaped = False
    for byte in raw:
        if in_string:
            if escaped:
                escaped = False
            elif byte == 0x5C:
                escaped = True
            elif byte == 0x22:
                in_string = False
        elif byte == 0x22:
            in_string = True
        elif byte in (0x7B, 0x5B):
            depth += 1
            if depth > MAX_INPUT_DEPTH + 8:  # allow the MCP envelope around args
                raise ToolingError("Input exceeds maximum JSON nesting depth", code="frame-too-deep")
        elif byte in (0x7D, 0x5D):
            depth -= 1


def _validate_wire_json(raw: bytes) -> None:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in items:
            if key in result:
                raise ToolingError("Duplicate JSON member", code="frame-duplicate-member")
            result[key] = value
        return result
    def constant(_value: str) -> None:
        raise ToolingError("Non-finite JSON number", code="frame-non-finite-number")
    def number(text: str) -> float:
        value = float(text)
        return value if math.isfinite(value) else constant(text)  # 1e999
    try:
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant, parse_float=number)
    except ToolingError:
        raise
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ToolingError("Malformed JSON-RPC frame", code="frame-malformed") from exc
    if b"\\u" in raw:
        # An escape can write half of a surrogate pair. Python reads it and the SDK's parser does not, so
        # the frame would be dropped there with no reply.
        try:
            json.dumps(value, ensure_ascii=False).encode("utf-8")
        except UnicodeError as exc:
            raise ToolingError("Malformed JSON-RPC frame", code="frame-malformed") from exc
    # Allow the bounded JSON-RPC envelope around a 32-level tool argument.
    try:
        _check_depth(value, depth=-4)
    except ToolingError as exc:
        raise ToolingError(str(exc), code="frame-too-deep") from exc


def main(argv: list[str] | None = None) -> int:
    """Standalone entry point; CLI integration may call :func:`serve_stdio`."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--result-parent", type=Path, required=True)
    parser.add_argument("--grant-store", type=Path)
    parser.add_argument("--enable-runtime", action="store_true")
    parser.add_argument("--worktree-root", action="append", default=[], type=Path)
    parser.add_argument("--telemetry", choices=("off", "local"), default="off")
    parser.add_argument("--system-one", choices=("off", "shadow"), default="off")
    args = parser.parse_args(argv)
    try:
        config = ToolingConfig(args.source_root, args.result_parent, args.grant_store,
                               args.enable_runtime, tuple(args.worktree_root), telemetry=args.telemetry,
                               system_one=args.system_one)
        asyncio.run(serve_stdio(config))
        return 0
    except (RuntimeError, ToolingError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


__all__ = ["ToolingConfig", "ToolingService", "ToolingError", "create_server", "serve_stdio", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
