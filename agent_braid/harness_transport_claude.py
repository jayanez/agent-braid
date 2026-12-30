# SPDX-License-Identifier: AGPL-3.0-only
"""Native Claude transport behind the contained launcher (SPEC-065 T006).

``NativeClaudeTransport`` is the ``kind = "native"`` ``ClaudeTransport``. It never starts a
process itself: every launch, the version probe included, goes through the T005 backend's
``launch`` entry point, which applies the NC-11 pre-session (F4) check, the deny-default
profile and the NC-8 limits. This module adds what only the transport can know:

* K2: ``verify_containment`` (called by ``run_claude`` before anything launches) refuses
  unless the backend passes ``harness_lab._check_backend`` and the manifest's
  ``containment.qualificationSha256``, ``hostQualificationSha256``, ``host.executableSha256``
  and ``host.build`` equal the backend's verified records and pinned policy.
* K4: ``argv[0]`` is the backend's absolute pinned executable, hash-checked at every launch;
  a bare ``claude`` is never resolved through ``PATH``. ``NATIVE_ENV_ALLOW`` only says in the
  plan which variables the child gets of its account (NC-5, NC-7); the backend does not read it.
* K1: the launcher streams stdout to ``on_output`` while the child runs; the first ``init``
  event with an ``apiKeySource`` outside the subscription set kills the group at once and
  the output is cut at that line, so no ``assistant``/``result`` event is ever accepted.
  A later ``init`` with such a source kills the group too. A line counts as soon as its event is
  complete, with or without its line end (R8). A launcher without ``on_output`` or ``on_start`` is
  refused: neither check is ever deferred to the end.
* R3: the plan must be the one that ``build_plan`` makes from its own request and prompt, so no
  argument that the request checks never saw reaches the launcher.
* the quota gate (T004) before the launch, one attempt per transport instance, no retry and
  no alternative route.
* R2: one session for each manifest, in every process, whatever the attempt id: the native profile
  fixes ``maxNativeSessions`` at 1, so each unit of a cohort needs its own manifest. The launcher
  calls ``on_start`` after all its checks and right before the process starts, and there the
  transport creates a claim file in ``.claims`` of the run root; when the file is there, the
  session was used. A launcher that refuses before that uses nothing. A claim has no end date and
  no code removes it. The T009 probe sessions have no manifest and no attempt id, so they take
  none: their runner counts them (NC-10).

Results are evidence, never authorization; the stream, route and drift checks stay in
``run_claude``. Nothing here reads a quota source or a clock beyond the injected ones.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import fcntl
import inspect
import os
from pathlib import Path
import re
import stat
import threading
from typing import Any

from . import harness_quota
from .harness_host_claude import (
    ENV_DENY, SUBSCRIPTION_KEY_SOURCES, ClaudeHostError, ClaudeRequest, ClaudeTransport, HostLimits,
    HostQualification, HostRun, LaunchPlan, build_plan, checked_again, parse_version)
from .harness_lab import ContainmentBackend, LabError, Qualification, _check_backend
from .harness_manifest import NATIVE_BUILD, NATIVE_PROFILE, HarnessManifest, ManifestError, require_view
from .system_one import InvalidDecision, canonical, parse_json

# NC-5 (dedicated user, authenticated by the token file in its config dir, amended 2026-11-04) and NC-7
# (config and temp locations): what the plan declares. No launcher reads it: the backend makes the whole
# environment of the child from nothing (``ContainmentPolicy.child_environment``, R13). The token
# variable is not among them: the backend's supervisor reads the file and sets it in the child only, so
# the transport and the parent environment never hold the value.
NATIVE_ENV_ALLOW = ("CLAUDE_CONFIG_DIR", "HOME", "PATH", "TMPDIR")
VERSION_WALL_SECONDS = 10
VERSION_MAX_OUTPUT_BYTES = 4096
MAX_INIT_BYTES = 65_536  # an init line longer than this is not an init line
_RELAY_SECONDS = 0.05
CLAIMS = ".claims"  # in the run root, where the backend reserves every name that starts with a dot
CLAIM_FORMAT = "braid-harness-attempt-claim/v0.2"  # v0.1 had one claim for each pair of manifest and attempt id
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_HASH = re.compile(r"[0-9a-f]{64}\Z")


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ClaudeHostError(reason)


def _file_sha256(path: str) -> str | None:
    """Hash of a regular, non-symlinked file, or ``None``; the backend re-checks trust."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        return sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _sync(descriptor: int) -> None:
    """To the disk itself where the system can (macOS ``fsync`` stops at the cache of the drive)."""
    try:
        fcntl.fcntl(descriptor, fcntl.F_FULLFSYNC)
    except (AttributeError, OSError):
        os.fsync(descriptor)


class _InitWatch:
    """Live K1 watcher fed with stdout chunks; decides at each complete event.

    ``violation`` is ``"route"`` when an ``init`` reports a key source outside the
    subscription set, ``"no-init"`` when an ``assistant``/``result`` event or an oversized
    line comes before the first ``init``. ``keep`` is how many stdout bytes may reach ``run_claude``.
    An event without its line end can already stop the session, up to the size of an ``init`` line; a longer one
    waits for its line end, because the pieces of a long line would be read again and again. An ``init`` is
    accepted only at its line end: more text on its line makes the line no ``init`` (W1).
    """

    def __init__(self, stop: threading.Event):
        self._stop = stop
        self._buffer = bytearray()  # the line that has no line end yet
        self._seen = 0  # bytes of complete lines consumed
        self.received = 0
        self.started = False  # an ``init`` line with a subscription source ended
        self.done = False
        self.violation: str | None = None
        self.keep = 0

    def feed(self, data: bytes) -> None:
        self.received += len(data)
        if self.done:
            return
        *ended, rest = data.split(b"\n")  # each byte is moved once, whatever the number of lines is
        for piece in ended:
            self._buffer += piece
            line, start = bytes(self._buffer), self._seen
            self._buffer.clear()
            if not self.started and len(line) > MAX_INIT_BYTES:
                self._reject("no-init", start)
                return
            self._seen += len(line) + 1
            self._line(line, start, self._seen, ended=True)
            if self.done:
                return
        self._buffer += rest
        size = len(self._buffer)
        if size > MAX_INIT_BYTES:
            if not self.started:
                self._reject("no-init", self._seen)
        elif rest.rstrip().endswith(b"}"):  # the beginning of a JSON object is never one itself (R8)
            self._line(bytes(self._buffer), self._seen, self._seen + size, ended=False)

    def _line(self, line: bytes, start: int, end: int, *, ended: bool) -> None:
        try:
            event = parse_json(line) if line.strip() else None
        except InvalidDecision:
            event = None  # malformed lines are classified by run_claude
        kind = event.get("type") if type(event) is dict else None
        if kind == "system" and event.get("subtype") == "init":
            source = event.get("apiKeySource")
            if type(source) is str and source in SUBSCRIPTION_KEY_SOURCES:  # unhashable values are a route violation
                self.started = self.started or ended
            else:
                self._reject("route", end)
        elif not self.started and kind in ("assistant", "result"):
            self._reject("no-init", start)

    def _reject(self, violation: str, keep: int) -> None:
        self.done, self.violation, self.keep = True, violation, keep
        self._stop.set()  # the launcher kills and settles the group on this event


class NativeClaudeTransport(ClaudeTransport):
    """Single-attempt native transport over a verified ``ContainmentBackend``.

    ``backend`` must expose ``policy`` (pinned ``claude`` path and hash, ``claude_version``),
    ``qualification``, ``host_qualification`` and ``launch`` with the hooks ``on_output`` and ``on_start``.
    ``quota`` selects the T004 gate: ``("cohort", state)`` or ``("probe", sessions_started)``;
    ``pre_reading`` is the fresh NC-6 reading and ``clock`` returns a timezone-aware datetime.
    """

    kind = "native"

    def __init__(self, backend: ContainmentBackend, *, workdir: Path | str, pre_reading: Any,
                 quota: tuple[str, Any], clock: Callable[[], datetime],
                 environ: Any = None):
        _require(isinstance(backend, ContainmentBackend) and backend.kind == "native"
                 and hasattr(backend, "policy") and hasattr(backend, "launch"), "invalid-backend")
        _require(isinstance(backend.qualification, Qualification)
                 and isinstance(backend.host_qualification, HostQualification), "invalid-backend")
        _require({"on_output", "on_start"} <= set(inspect.signature(backend.launch).parameters),
                 "live-init-unsupported")
        _require(type(quota) is tuple and len(quota) == 2 and type(quota[0]) is str
                 and quota[0] in ("cohort", "probe") and callable(clock), "invalid-quota")
        self.backend = backend
        self._workdir = workdir
        self._pre_reading = pre_reading
        self._quota = quota
        self._clock = clock
        self._environ = os.environ if environ is None else environ
        self._attempted = False
        self._attempt: tuple[str, str] | None = None
        self._start_seen = False
        self.run_evidence: list[dict] = []

    # -- K2 -------------------------------------------------------------------------------

    def verify_containment(self, manifest: HarnessManifest, qualification: Any, now: int) -> None:
        backend, policy = self.backend, self.backend.policy
        try:
            manifest = require_view(manifest)
        except ManifestError:
            raise ClaudeHostError() from None
        try:
            _check_backend(backend, manifest, now)
        except LabError as exc:
            raise ClaudeHostError(exc.reason) from None
        data = manifest.data
        _require(data["profile"] == NATIVE_PROFILE, "native-host-unqualified")
        _require(isinstance(qualification, HostQualification)
                 and qualification.sha256 == backend.host_qualification.sha256
                 and data["hostQualificationSha256"] == qualification.sha256
                 and data["containment"]["qualificationSha256"] == backend.qualification.sha256
                 and data["containment"]["backend"] == backend.qualification.backend,
                 "qualification-mismatch")
        _require(data["host"]["executableSha256"] == policy.claude_sha256, "executable-mismatch")
        _require(data["host"]["build"] == policy.claude_version == NATIVE_BUILD, "build-mismatch")

    # -- R2 -------------------------------------------------------------------------------

    def bind_attempt(self, manifest_sha256: str, attempt_id: str) -> None:
        """Keep the pair in memory; the start of the process takes the claim, so a refusal before it uses nothing."""
        _require(type(manifest_sha256) is str and _HASH.fullmatch(manifest_sha256) is not None
                 and type(attempt_id) is str and attempt_id != "", "invalid-launch-plan")
        self._attempt = (manifest_sha256, attempt_id)

    def _claim(self) -> None:
        """Create the claim of the bound manifest, or refuse: ``attempt-exhausted`` when it is there already.

        Creation with ``O_EXCL`` decides between two processes, and the content decides nothing: a claim
        that a crash or a full disk cut short still says that the attempt was used.
        """
        self._start_seen = True
        if self._attempt is None:
            return  # probe mode: ``run`` refused a cohort run already
        manifest_sha256, attempt_id = self._attempt
        content = canonical({
            "manifestSha256": manifest_sha256, "attemptId": attempt_id,
            "format": CLAIM_FORMAT, "qualificationSha256": self.backend.qualification.sha256,
            "claimedAt": self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        opened: list[int] = []
        try:
            opened.append(root := os.open(self.backend.policy.run_root, _DIRECTORY))
            try:
                os.mkdir(CLAIMS, 0o700, dir_fd=root)
            except FileExistsError:
                pass
            opened.append(folder := os.open(CLAIMS, _DIRECTORY, dir_fd=root))
            info = os.fstat(folder)
            _require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700, "invalid-launch-plan")
            try:
                claim = os.open(sha256(canonical({"manifestSha256": manifest_sha256})).hexdigest(),
                                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                                0o600, dir_fd=folder)
            except FileExistsError:
                raise ClaudeHostError("attempt-exhausted") from None
            opened.append(claim)
            while content:
                content = content[os.write(claim, content):]
            for descriptor in (claim, folder, root):
                _sync(descriptor)
        except OSError:
            raise ClaudeHostError("invalid-launch-plan") from None
        finally:
            for descriptor in opened:
                os.close(descriptor)

    # -- launches -------------------------------------------------------------------------

    def _pinned(self) -> str:
        """K4: the absolute pinned path, hash-checked now; never a ``PATH`` lookup."""
        policy = self.backend.policy
        _require(os.path.isabs(policy.claude), "executable-unavailable")
        digest = _file_sha256(policy.claude)
        _require(digest is not None, "executable-unavailable")
        _require(digest == policy.claude_sha256, "executable-drift")
        return policy.claude

    def _no_deny_variables(self) -> None:
        _require(not any(name in self._environ for name in ENV_DENY), "env-deny-present")

    def _launch(self, argv: tuple[str, ...], stdin: bytes, *, wall: int, max_output: int,
                cancel: threading.Event, on_output: Callable[[bytes], None] | None = None,
                on_start: Callable[[], None] | None = None) -> HostRun:
        try:
            return self.backend.launch(argv, stdin, cwd=self._workdir, wall_seconds=wall,
                                       max_output_bytes=max_output, cancel=cancel,
                                       on_output=on_output, on_start=on_start)
        except LabError as exc:
            raise ClaudeHostError(exc.reason) from None

    def version(self) -> str:
        self._no_deny_variables()
        run = self._launch((self._pinned(), "--version"), b"", wall=VERSION_WALL_SECONDS,
                           max_output=VERSION_MAX_OUTPUT_BYTES, cancel=threading.Event())
        _require(isinstance(run, HostRun) and run.exit_code == 0 and run.settled
                 and not (run.timed_out or run.cancelled or run.output_truncated), "version-unavailable")
        try:
            text = run.stdout.decode("ascii").strip()
        except UnicodeDecodeError:
            raise ClaudeHostError("invalid-version") from None
        _require(".".join(map(str, parse_version(text))) == self.backend.policy.claude_version,
                 "version-drift")  # NC-4: the exact pinned build, no window
        return text

    def _admit(self) -> None:
        mode, state = self._quota
        now = self._clock()
        if mode == "cohort":
            decision = harness_quota.admit(self._pre_reading, now, state)
        else:
            decision = harness_quota.admit_probe(self._pre_reading, now, state)
        self.run_evidence.append({
            "qualificationSha256": self.backend.qualification.sha256,
            "hostQualificationSha256": self.backend.host_qualification.sha256,
            "executableSha256": self.backend.policy.claude_sha256,
            "quotaProceed": decision.proceed, "quotaReason": decision.reason,
            "quota": dict(decision.evidence), "executionAuthorization": False})
        _require(decision.proceed, "quota-stop")

    def run(self, plan: LaunchPlan, prompt: bytes, limits: HostLimits,
            cancel: threading.Event) -> HostRun:
        _require(not self._attempted, "attempt-exhausted")  # no retry, no second route
        self._attempted = True
        _require(type(plan) is LaunchPlan and isinstance(cancel, threading.Event)
                 and type(prompt) is bytes, "invalid-launch-plan")
        try:
            limits = checked_again(limits, HostLimits)
            expected = build_plan(checked_again(plan.request, ClaudeRequest), prompt)
        except ClaudeHostError:
            raise ClaudeHostError("invalid-launch-plan") from None
        _require(plan == expected, "invalid-launch-plan")
        _require(self._attempt is not None or self._quota[0] == "probe", "invalid-launch-plan")
        self._no_deny_variables()
        self._admit()  # T004 gate; the F4 check (NC-11) runs inside the backend's launch
        plan = replace(expected, argv=(self._pinned(), *expected.argv[1:]), env_allow=NATIVE_ENV_ALLOW)
        stop, finished = threading.Event(), threading.Event()
        watch = _InitWatch(stop)

        def relay() -> None:  # the caller's cancel also stops the launcher
            while not finished.wait(_RELAY_SECONDS):
                if cancel.is_set():
                    stop.set()
                    return

        relayer = threading.Thread(target=relay, daemon=True)
        relayer.start()
        try:
            run = self._launch(plan.argv, prompt, wall=limits.wall_seconds,
                               max_output=limits.max_output_bytes, cancel=stop,
                               on_output=watch.feed, on_start=self._claim)
        finally:
            finished.set()
            relayer.join()
        _require(isinstance(run, HostRun) and type(run.stdout) is bytes, "invalid-transport-result")
        _require(self._start_seen, "invalid-transport-result")  # a launcher that never asked: no claim holds the run
        watch.feed(run.stdout[watch.received:])  # bytes a launcher did not stream live
        return self._finish(run, watch)

    def _finish(self, run: HostRun, watch: _InitWatch) -> HostRun:
        if watch.violation == "no-init":
            self.run_evidence.append({"initKill": "no-init-before-output"})
            raise ClaudeHostError("init-missing")
        if watch.violation == "route":
            self.run_evidence.append({"initKill": "route-unverified"})
            # R7: the rest of what the backend measured (survivors, clean-up, connections) stays
            return replace(run, stdout=run.stdout[:watch.keep], exit_code=None, timed_out=False, cancelled=True)
        return run
