#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T017 and T018 (REQ-011 / SC-012): owner-run, bounded driver of native laboratory attempts for the H1 measurement.

NOT an authorization. Owner decision 2026-12-13 ("Un driver nuevo, acotado y propio de SPEC-086"): this driver runs at
most ``MAX_ATTEMPTS`` serial native attempts (default ``DEFAULT_ATTEMPTS`` = 20, the registered minimum of
``evidence/h1-real-registration-20261213.json``) on the SPEC-048 laboratory under the SPEC-065 containment and writes the
laboratory root that ``scripts/har_otel_capture.py`` reads: SPEC-048 journals, SPEC-048 observations, one registration
and one report, both in the SPEC-049 formats and carrying per-attempt ids. Afterwards it prints the capture and the
measurement commands. It never runs the measurement and never runs the capture.

Every attempt is the fixed read-only Haiku unit of SPEC-048/T008 (``harness_hosts_native.unit_inputs``), started through
the public entry points only: ``issued_records``, ``qualified_policy``, ``guard_unhashed``, ``unit_inputs`` and
``run_native_unit`` over ``MacOSContainment``. No SPEC-065 or MDRV-04 file is changed or re-implemented.

Gates, in order. Each refuses before anything native starts:

1. attempt count: 1 to ``MAX_ATTEMPTS``;
2. the commit: in a git checkout, a clean one (``git status --porcelain`` empty) and its HEAD; in the root-owned code
   copy of the lab (T018) there is no ``.git``, so the root launcher passes its pinned commit (``--commit``), which must
   match the copy's name ``repo-<7 hex>``; the yes-line names that commit;
3. the SPEC-065 issuance file, bound by the owner's SHA-256, parsed by ``issued_records`` and unexpired; its id is the
   first 12 hex digits of that SHA-256;
4. the SPEC-065 pre-flight of the T009/T008 drivers (dedicated account, own session, pins, pinned interpreter started
   with ``-B -I``, root-owned code tree) and the MDRV-04 guard;
5. ``--dry-run`` stops here, with no quota and no model;
6. the owner's yes-line, read from ``/dev/tty``: ``yes har-otel-h1 run <attempts> <commit12> <issuance12> subscription``;
   the last word confirms that no API key or pay-per-use route applies;
7. per attempt, the existing quota gate through ``run_native_unit`` (``harness_quota``, D2 caps: no extra usage, weekly
   at most 80 %, 5-hour start below 90 %, at most 10 % of the 5-hour window per session) and additional cash of EUR 0.
   The usage readings before and after every unit are agent-read from the desktop usage API (owner decision OD-9,
   2026-12-17, as SPEC-048 T008-14): the SPEC-049 T014 ``DropReader`` asks the orchestrator through the drop
   directories of ``evidence/owner-decisions-20261217-h1-readings.json``, a record pinned by SHA-256 here. The owner
   types only ``sudo`` and the yes-line.

Limits that matter and are stated, not hidden:

* D2 allows 16 units and 15 % of the weekly window per cohort. The attempts are split in segments of at most
  ``SEGMENT_ATTEMPTS``; every segment is its own cohort with its own baseline reading and its own journal directory
  (a journal holds at most 16 attempts). The driver additionally stops when the weekly window rose by
  ``COHORT_MAX_WEEKLY`` points since the first baseline of the whole run, so the 15 % cap holds for the run, not per segment.
* Journal reservations are driver-local accounting records bound to the owner's yes-line. They are not SPEC-048
  operator admissions (those allow one reservation each) and they authorize nothing.
* The report is written by this driver, not by ``harness_evaluation.evaluate``: no oracle or verdict grades the unit, so a
  completed attempt is ``ungraded`` and any other terminal state is ``not-completed``; planned but never started
  attempts are ``not-attempted`` rows without an attempt id. The registration declares arm A (the base) and arm C
  (the candidate); every attempt runs the candidate, so every row is arm C.
* The laboratory root keeps raw observations (SPEC-048 retention rules apply). ``har_otel_capture.py`` redacts them to
  metadata; the owner deletes the root afterwards.

Exit codes: 0 finished; 2 refusal or stop (records of attempts that ran are still written); 130 interrupted.
``executionAuthorization`` is false in every output.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import har_otel_capture as capture  # noqa: E402
import har_t008_unit as t8  # noqa: E402  (reused unchanged: usage readings, host summary, pinned inputs)
import har_t009_attempt as t9  # noqa: E402
import har_t014_cohort as t14  # noqa: E402  (its DropReader is the reading source; it does not import this module)
from agent_braid import harness_admission as admission  # noqa: E402
from agent_braid import harness_containment_macos as _mac  # noqa: E402
from agent_braid import harness_host_claude as hc  # noqa: E402
from agent_braid import harness_hosts as hh  # noqa: E402
from agent_braid import harness_hosts_native as hn  # noqa: E402
from agent_braid import harness_journal as journal  # noqa: E402
from agent_braid import harness_lab as lab  # noqa: E402
from agent_braid import harness_manifest as manifests  # noqa: E402
from agent_braid import harness_qualification_probes as _probes  # noqa: E402
from agent_braid import harness_quota  # noqa: E402
from agent_braid.harness_evaluation import ARMS, REGISTRATION_FORMAT, REPORT_FORMAT  # noqa: E402
from agent_braid.harness_observation import verify_inventory  # noqa: E402
from agent_braid.system_one import canonical  # noqa: E402

DEFAULT_ATTEMPTS = 20
MAX_ATTEMPTS = 25
SEGMENT_ATTEMPTS = 10  # one cohort, one baseline, one journal directory; below D2's 16 units and the journal's 16 attempts
COHORT_MAX_WEEKLY = harness_quota.COHORT_MAX_WEEKLY  # weekly points the whole run may use after its first baseline
YES_PREFIX = "yes har-otel-h1 run"
UNIT_ID = "h1-unit"
RESERVATION_SECONDS = 200  # a reservation may live at most 300 s (harness_admission)
READING_REUSE_SECONDS = 120  # an "after" reading this young serves as the next "before" reading
# owner decision OD-9 (2026-12-17): the usage readings of the H1 run come from the desktop usage API, read by the
# orchestrator and dropped in READING_DROP (operator account, closed to others); the driver writes each request into
# READING_REQUESTS, the published lab directory of the H1 launcher
READING_DECISION = "specs/086-harness-otel-telemetry/evidence/owner-decisions-20261217-h1-readings.json"
READING_DECISION_SHA256 = "525b83506a7a3a0ed1dc005934b04d01650b3db431eda1a1ac2ffaece7b36aa2"
READING_VERSION = "spec086-owner-readings-v1"
READING_DROP = "/Users/Shared/braid-h1-reading"
READING_REQUESTS = "/Users/Shared/braid-h1-lab"
REPORTED_ARM = "C"
PROFILE_FORMAT = "braid-har-otel-h1-profile/v0.1"
GO_FORMAT = "braid-har-otel-h1-owner-go/v0.1"
SESSION = "00000000-0000-4000-8000-%012d"
_STAMP = "%Y-%m-%dT%H:%M:%SZ"


class Refused(Exception):
    """The run must not start (or must stop); ``reasons`` are fixed codes, never values."""

    def __init__(self, *reasons: str):
        super().__init__(", ".join(reasons))
        self.reasons = list(reasons)


# --- gates ----------------------------------------------------------------------------------------------------


def check_attempts(value: object) -> int:
    if type(value) is not int or value < 1:
        raise Refused("attempts-invalid")
    if value > MAX_ATTEMPTS:
        raise Refused("attempts-over-max")
    return value


def _git(*args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        raise Refused("git-unavailable") from None
    return done.stdout


def _commit_hex(value: object) -> bool:
    return type(value) is str and len(value) == 40 and all(c in "0123456789abcdef" for c in value)


def checkout(git=_git, pinned: str | None = None, root: Path | None = None) -> str:
    """The commit the run is bound to.

    Without ``pinned``: HEAD of a clean git checkout (a dirty one refuses). With ``pinned`` (T018, the root launcher's
    commit): the installed code copy has no ``.git``, so git is never called. The commit is attested by the install
    chain (the installer fetches it by hash, stages exactly its tracked files and renders the root-owned launcher that
    holds it, and the copy is named ``repo-<7 hex>``) and by the pre-flight check ``repository-code-root-owned``; it is
    not recomputed here. The pin must be 40 lowercase hex, name the copy, and the copy must not be a checkout.
    """
    if pinned is not None:
        root = Path(ROOT if root is None else root)
        if not _commit_hex(pinned):
            raise Refused("commit-pin-invalid")
        if (root / ".git").exists() or (root / ".git").is_symlink() or root.is_symlink():
            raise Refused("commit-pin-on-checkout")
        if root.name != f"repo-{pinned[:7]}":
            raise Refused("commit-pin-mismatch")
        return pinned
    if git("status", "--porcelain").strip():
        raise Refused("checkout-not-clean")
    commit = git("rev-parse", "HEAD").strip()
    if not _commit_hex(commit):
        raise Refused("commit-unreadable")
    return commit


def _file(path: str | Path, name: str) -> bytes:
    path = Path(path) if Path(path).is_absolute() else ROOT / path
    try:
        return path.read_bytes()
    except OSError:
        raise Refused(f"{name}-missing") from None


def issuance_id(raw: bytes) -> str:
    return sha256(raw).hexdigest()[:12]


def expected_yes(attempts: int, commit: str, issuance: str) -> str:
    """The yes-line; its last word is the route (no API key or pay-per-use applies), as T008 asked it separately."""
    return f"{YES_PREFIX} {attempts} {commit[:12]} {issuance} {hh.ROUTE}"


def reading_decision(root: Path = ROOT) -> dict:
    """The owner's OD-9 record, bound by its SHA-256: the usage readings are agent-read from the desktop usage API."""
    try:
        raw = (Path(root) / READING_DECISION).read_bytes()
    except OSError:
        raise Refused("reading-decision-missing") from None
    if sha256(raw).hexdigest() != READING_DECISION_SHA256:
        raise Refused("reading-decision-drift")
    try:
        value = json.loads(raw)
    except ValueError:
        raise Refused("reading-decision-invalid") from None
    if not (type(value) is dict and value.get("recordVersion") == READING_VERSION
            and value.get("executionAuthorization") is False and value.get("readingSource") == t14.AGENT_SOURCE):
        raise Refused("reading-decision-invalid")
    return value


def drop_reader(args, say, clock, sleep=time.sleep):
    """The reading source of the run: the orchestrator's drop (SPEC-049 T014 ``DropReader``). There is no typed fallback."""
    try:
        uid = pwd.getpwnam(args.operator_account).pw_uid
    except (KeyError, TypeError):
        raise Refused("reading-drop-operator-unknown") from None
    return t14.DropReader(Path(args.reading_drop), Path(args.reading_requests), uid, hh.ROUTE, say, clock, sleep)


def reading_route(args) -> dict:
    """Check the reading route before the yes line: the operator account resolves and the drop directory is a real
    directory (not a symlink) owned by it and closed to group and other writes. Booleans only, no path."""
    try:
        uid = pwd.getpwnam(args.operator_account).pw_uid
    except (KeyError, TypeError):
        raise Refused("reading-drop-operator-unknown") from None
    try:
        info = os.lstat(args.reading_drop)
    except (OSError, TypeError, ValueError):
        raise Refused("reading-drop-unsafe") from None
    if not (stat.S_ISDIR(info.st_mode) and info.st_uid == uid and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
        raise Refused("reading-drop-unsafe")
    return {"dropOwnerOk": True, "dropClosed": True, "dropIsRealDirectory": True}


def read_yes(expected: str, open_tty=lambda: open("/dev/tty", encoding="utf-8")) -> None:
    """The owner's yes-line from the terminal itself; anything but the exact line refuses."""
    try:
        tty = open_tty()
    except OSError:
        raise Refused("no-terminal") from None
    try:
        print(f'Type exactly "{expected}" to start (the last word confirms that no API key or pay-per-use route '
              f'applies); anything else stops: ', end="", file=sys.stderr, flush=True)
        answer = tty.readline().rstrip("\n")
    except (OSError, ValueError):
        answer = ""
    finally:
        tty.close()
    if answer != expected:
        raise Refused("no-yes-line")


def load_trusted(args) -> tuple[hn.IssuedRecords, bytes, object, dict, hh.D2Caps]:
    """Issuance (bound by the owner's hashes), qualified policy, host decisions and D2 caps; refuses on any drift."""
    raw = _file(args.issuance, "issuance")
    if sha256(raw).hexdigest() != args.issuance_sha256:
        raise Refused("issuance-drift")
    try:
        issued = hn.issued_records(raw, containment_sha256=args.containment_sha256, host_sha256=args.host_sha256)
        environment = json.loads(_file(args.environment, "environment"))
        policy = hn.qualified_policy(
            environment, account=args.account, run_root=args.run_root, config_dir=args.config_dir,
            claude=args.claude, interpreter=args.interpreter, interpreter_sha256=args.interpreter_sha256 or "",
            interpreter_root=args.interpreter_root, proxy_port=args.proxy_port)
        hn.guard_unhashed(ROOT / "agent_braid")
        decisions = hh.parse_profile_decisions(_file(args.profile_decisions, "decision-record"),
                                               expected_sha256=args.profile_decisions_sha256)
        caps = hh.parse_d2_caps(_file(t8.D2_CAPS, "d2-caps"), expected_sha256=t8.D2_CAPS_SHA256)
    except (hn.NativeWiringError, _mac.LabError) as exc:
        raise Refused(f"native-wiring:{exc.reason}") from None
    except hh.HostGateError as exc:
        raise Refused(f"decision-record:{exc.reason}") from None
    except ValueError:
        raise Refused("environment-unreadable") from None
    if caps.additional_cash_eur != 0:
        raise Refused("cash-not-zero")
    return issued, raw, policy, decisions, caps


def lab_root_ready(path: Path) -> Path:
    """A new or empty directory outside the checkout; created private only after the yes-line."""
    path = Path(path)
    if not path.is_absolute():
        raise Refused("lab-root-not-absolute")
    real = path.resolve()
    if real == ROOT or ROOT in real.parents or real in ROOT.parents:
        raise Refused("lab-root-inside-checkout")
    if path.is_symlink() or (path.exists() and (not path.is_dir() or any(path.iterdir()))):
        raise Refused("lab-root-not-empty")
    if not real.parent.is_dir():
        raise Refused("lab-root-parent-missing")
    return real


# --- records --------------------------------------------------------------------------------------------------


def _write_new(path: Path, data: bytes) -> None:
    """Create ``path`` exclusively, private, never through a symlink."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def reservation(manifest, *, attempt_id: str, environment_sha256: str, go: dict, now: int) -> admission.Reservation:
    """Driver-local accounting receipt for one attempt, bound to the owner's go; it authorizes nothing."""
    bound = canonical({**go, "attemptId": attempt_id})
    return admission.Reservation(canonical({
        "format": admission.RECEIPT_FORMAT, "id": f"r-{attempt_id}", "admissionSha256": sha256(bound).hexdigest(),
        "manifestSha256": manifest.sha256, "envelopeSha256": environment_sha256, "reservedAt": now,
        "expiresAt": now + RESERVATION_SECONDS, "reservedJournalBytes": 1 << 20, "executionAuthorization": False}))


def lab_result(result: hc.ClaudeHostResult) -> lab.LabResult:
    """The SPEC-048 view of a host result, so the journal records its terminal state as observed."""
    return lab.LabResult(result.observation, "native", result.exit_code, result.timed_out, result.output_truncated,
                         result.settled, False)  # the workdir is removed when the run ends, not now


def profile_sha256(issued: hn.IssuedRecords, policy) -> str:
    """The matched profile of the registration: native profile and the qualification pins it ran under."""
    return sha256(canonical({"format": PROFILE_FORMAT, "profile": manifests.NATIVE_PROFILE,
                             "environmentSha256": issued.environment_sha256,
                             "containmentSha256": issued.containment_sha256,
                             "hostQualificationSha256": issued.host_sha256,
                             "claudeSha256": policy.claude_sha256})).hexdigest()


def write_evaluation(lab_root: Path, manifest, issued, policy, planned: int, outcomes: list[tuple[str, str]]) -> dict:
    """Registration and report with per-attempt ids, in exactly the shapes ``har_otel_capture`` reads."""
    registration = {"format": REGISTRATION_FORMAT, "cohort": "native", "profileSha256": profile_sha256(issued, policy),
                    "arms": {"A": {"role": ARMS["A"], "candidateSha256": manifest.data["base"]["sha256"]},
                             "C": {"role": ARMS["C"], "candidateSha256": manifest.data["candidate"]["sha256"]}},
                    "units": [{"unitId": UNIT_ID}], "executionAuthorization": False}
    raw = canonical(registration)
    _write_new(lab_root / "registrations" / "registration.json", raw)
    rows = [{"unitId": UNIT_ID, "arm": REPORTED_ARM, "attemptId": attempt, "outcome": outcome}
            for attempt, outcome in outcomes]
    rows += [{"unitId": UNIT_ID, "arm": REPORTED_ARM, "attemptId": None, "outcome": "not-attempted"}
             for _ in range(planned - len(outcomes))]
    report = {"format": REPORT_FORMAT, "cohort": "native", "registrationSha256": sha256(raw).hexdigest(),
              "rows": rows, "executionAuthorization": False}
    _write_new(lab_root / "reports" / "evaluation.json", canonical(report))
    return {"registrationSha256": sha256(raw).hexdigest(), "rows": len(rows)}


def self_check(lab_root: Path, scratch: Path | None) -> dict:
    """Run the capture over the root into a scratch directory and keep only its counts; the output is removed."""
    holder = Path(tempfile.mkdtemp(prefix="h1-selfcheck-", dir=scratch))
    try:
        manifest = capture.capture(lab_root, holder / "out")
    except capture.CaptureError as exc:
        return {"accepted": False, "reason": exc.reason}
    except OSError:
        return {"accepted": False, "reason": "io-error"}
    finally:
        shutil.rmtree(holder, ignore_errors=True)
    keys = ("boundAttempts", "unboundAttempts", "reportsWithoutRegistration", "records", "refused")
    return {"accepted": not manifest["refused"], **{k: manifest[k] for k in keys}}


# --- the run --------------------------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    p = t9.parser()
    p.description = "SPEC-086 T017 bounded native attempts for the H1 measurement (owner-run)"
    p.allow_abbrev = False
    p.add_argument("--attempts", type=int, default=DEFAULT_ATTEMPTS,
                   help=f"serial attempts, 1 to {MAX_ATTEMPTS} (default {DEFAULT_ATTEMPTS})")
    p.add_argument("--lab-root", type=Path, required=True,
                   help="new or empty absolute directory outside the checkout; the converter inputs are written here")
    p.add_argument("--scratch-root", type=Path, default=None,
                   help="temporary root of the launcher (removed by it); holds only the capture self-check")
    p.add_argument("--issuance", default=t8.ISSUANCE, help="SPEC-065 issuance record to run under")
    p.add_argument("--issuance-sha256", default=t8.ISSUANCE_SHA256)
    p.add_argument("--containment-sha256", default=t8.TRUSTED["containment_sha256"])
    p.add_argument("--host-sha256", default=t8.TRUSTED["host_sha256"])
    p.add_argument("--environment", default=t8.ENVIRONMENT, help="environment.json of the issuance's bundle")
    p.add_argument("--profile-decisions", default=t8.FOUNDER_DECISIONS)
    p.add_argument("--profile-decisions-sha256", default=t8.FOUNDER_DECISIONS_SHA256)
    p.add_argument("--commit", default=None,
                   help="pinned commit of the root-owned code copy; set by the root launcher")
    p.add_argument("--reading-drop", default=READING_DROP,
                   help="directory (operator account, closed to others) where the orchestrator drops answer.json")
    p.add_argument("--reading-requests", default=READING_REQUESTS,
                   help="published lab directory where the driver writes request.json")
    return p


def _outcome_of(result: hc.ClaudeHostResult | None) -> str:
    """No oracle grades the unit: a completed attempt is ungraded, anything else is not completed."""
    return "ungraded" if result is not None and result.observation.to_dict()["terminal"] == "completed" \
        else "not-completed"


def run_driver(args, system, *, say=print, clock=lambda: datetime.now(timezone.utc), git=_git,
               open_tty=lambda: open("/dev/tty", encoding="utf-8"), preflight=t9.preflight, trusted=load_trusted,
               reader_of=drop_reader, route_of=reading_route, read=None, backend_factory=_mac.MacOSContainment, run_unit=hn.run_native_unit,
               make_run=hh.HostQualificationRun, workdirs=t9._workdirs, inventory_of=t9.read_inventory,
               probe_runner_of=_probes.make_f4_probe_runner) -> dict:
    attempts = check_attempts(args.attempts)
    commit = checkout(git, args.commit)
    issued, raw, policy, decisions, caps = trusted(args)
    reading_decision()
    now = clock()
    if int(now.timestamp()) + caps.unit_wall_seconds >= issued.expires_at:
        raise Refused("qualification-expiring")
    lab_root = lab_root_ready(args.lab_root)
    report = preflight(args, system)
    if report["verdict"] != "ready":
        raise Refused(*report["failed"])
    if report["observed"].get("environmentSha256") != issued.environment_sha256:
        raise Refused("environment-drift")
    go_id = issuance_id(raw)
    summary = {"verdict": "dry-run-ready" if args.dry_run else "h1-run", "attempts": attempts, "commit": commit,
               "issuanceId": go_id, "issuanceExpiresAt": issued.expires_at, "cashEur": caps.additional_cash_eur,
               "environmentSha256": issued.environment_sha256, "sessionKind": report["observed"]["session"]["kind"],
               "segmentAttempts": SEGMENT_ATTEMPTS, "executionAuthorization": False}
    if read is None:
        summary["readingRoute"] = route_of(args)  # before the dry-run summary and before the yes line
    if args.dry_run:
        return summary
    read_yes(expected_yes(attempts, commit, go_id), open_tty)
    go = {"format": GO_FORMAT, "attempts": attempts, "commit": commit, "issuanceSha256": sha256(raw).hexdigest()}
    reader = None if read is not None else reader_of(args, say, clock)
    read = read or reader

    lab_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(lab_root, 0o700)
    workdir, cleanup = workdirs(args.run_root)
    inventory = inventory_of(args.config_dir)
    probe_runner = probe_runner_of(arena_parent=args.arena_parent, workdir_factory=workdir)
    backend = backend_factory(policy, probe_runner=probe_runner, clock=time.time, operator_account=args.operator_account,
                              qualification=issued.containment, qualification_sha256=issued.containment_sha256,
                              host_qualification=issued.host, host_qualification_sha256=issued.host_sha256)
    started: list[tuple[str, str]] = []  # (attempt id, report outcome) of every attempt that launched
    stop = manifest = None
    try:
        export = canonical({"format": "braid-harness-export-inventory/v0.1", "allowedEventFields": ["text", "state"],
                            "secrets": [value for value, _ in inventory], "maxRetentionSeconds": 3600})
        manifest, context = hn.unit_inputs(
            environment_sha256=issued.environment_sha256, claude_sha256=policy.claude_sha256,
            containment_sha256=backend.qualification.sha256, host_qualification_sha256=backend.host_qualification.sha256)
        export_inventory = verify_inventory(export, expected_sha256=sha256(export).hexdigest())
        stop = _segments(args, attempts, issued, caps, decisions, manifest, context, export_inventory, backend, workdir,
                         lab_root, go, started, say=say, clock=clock, read=read, run_unit=run_unit,
                         make_run=make_run)
    except KeyboardInterrupt:
        stop = "interrupted"
        raise
    except (hh.HostGateError, hc.ClaudeHostError, _mac.LabError, hn.NativeWiringError, journal.JournalError) as exc:
        stop = exc.reason
    finally:
        backend.close()
        cleanup()
        if manifest is not None:  # whatever ran is recorded, also after a stop or an interruption
            write_evaluation(lab_root, manifest, issued, policy, attempts, started)
    checked = self_check(lab_root, args.scratch_root)
    out = lab_root.parent / (lab_root.name + "-redacted")
    summary.update(verdict="h1-run-finished" if stop is None and len(started) == attempts else "h1-run-stopped",
                   stopped=stop, started=len(started), labRoot=str(lab_root), selfCheck=checked,
                   readingProvenance={"source": t14.AGENT_SOURCE,
                                      "decision": {"path": READING_DECISION, "sha256": READING_DECISION_SHA256},
                                      "readings": list(getattr(reader, "provenance", ()))},
                   next={"capture": f"python3 scripts/har_otel_capture.py --lab-root {lab_root} --out {out}",
                         "measure": f"python3 scripts/har_otel_h1.py --records {out}"},
                   notes=["fewer than 20 bound attempts is inconclusive, not a pass (registered rule)",
                          "from the lab launcher: `h1-launch.sh export` runs the capture as the lab account and "
                          "scripts/har_otel_h1_import.py copies the published records into the evidence tree",
                          "the laboratory root keeps raw observations: delete it after the capture",
                          "the measurement is not run by this driver"])
    return summary


def _segments(args, attempts, issued, caps, decisions, manifest, context, inventory, backend, workdir, lab_root, go,
              started, *, say, clock, read, run_unit, make_run) -> str | None:
    """Serial attempts in segments; returns the stop reason, or None when every attempt ran."""
    first_weekly = None
    index = 0
    for segment, begin in enumerate(range(0, attempts, SEGMENT_ATTEMPTS), start=1):
        baseline = read(f"BASELINE of segment {segment} (before its first attempt)")
        if baseline is None:
            return "baseline-reading-refused"
        first_weekly = baseline.weekly_percent if first_weekly is None else first_weekly
        run = make_run(decisions, caps, "claude", issued.environment_sha256, baseline)
        directory = lab_root / "journals" / f"segment-{segment:02d}"
        directory.mkdir(mode=0o700, parents=True)
        os.chmod(directory, 0o700)
        last_after = None
        for _ in range(begin, min(begin + SEGMENT_ATTEMPTS, attempts)):
            index += 1
            if int(clock().timestamp()) + caps.unit_wall_seconds >= issued.expires_at:
                return "qualification-expiring"
            before = last_after if last_after is not None and 0 <= clock().timestamp() - last_after.observed_at \
                <= READING_REUSE_SECONDS else read(f"BEFORE attempt {index} of {attempts}")
            if before is None:
                return "before-reading-refused"
            if before.weekly_percent - first_weekly >= COHORT_MAX_WEEKLY:
                return "run-weekly-cap-reached"
            attempt_id = f"{args.attempt}-{index:02d}"
            last_after = _attempt(args, attempt_id, directory, lab_root, issued, manifest, context, inventory, backend,
                                  workdir, go, run, before, started, index, clock=clock, read=read, run_unit=run_unit)
            say(f"[H1] attempt {index}/{attempts}: {started[-1][1]}")
            if run.stopped:
                return run.stopped
    return None


def _attempt(args, attempt_id, directory, lab_root, issued, manifest, context, inventory, backend, workdir, go, run,
             before, started, index, *, clock, read, run_unit):
    """One attempt: the journal start is written right before the launch, the end right after the settled unit."""
    begun = False
    last = {}

    def on_launch():
        nonlocal begun
        now = int(clock().timestamp())
        journal.begin_attempt(directory, manifest, attempt_id=attempt_id, now=now,
                              reservation=reservation(manifest, attempt_id=attempt_id,
                                                      environment_sha256=issued.environment_sha256, go=go, now=now))
        begun = True
        journal.checkpoint(directory, manifest, attempt_id=attempt_id, completed=[], pending=["dispatch"],
                           artifacts={}, now=now)

    def read_after():
        last["after"] = read(f"AFTER attempt {index}")
        return last["after"]

    try:
        outcome = run_unit(
            run=run, backend=backend, workdir=workdir(), containment=issued.host,
            containment_sha256=issued.host_sha256, manifest=manifest, context=context,
            request=hc.ClaudeRequest(session_id=SESSION % (index + int(time.time()) % 10**6), model=t8.MODEL),
            compatibility=hc.CompatibilityWindow((2, 1, 292), (2, 1, 293)), inventory=inventory,
            attempt_id=attempt_id, before=before, read_after=read_after, now=clock, retention_seconds=3600,
            settle_now=lambda: int(clock().timestamp()), on_launch=on_launch)
    except BaseException:
        if begun:  # launched, then failed: recovery records what was durably written, never a completion
            started.append((attempt_id, "not-completed"))
            try:
                journal.reconcile_attempt(directory, manifest, attempt_id=attempt_id, now=int(clock().timestamp()))
            except journal.JournalError:
                pass
        raise
    result = outcome.result
    started.append((attempt_id, _outcome_of(result)))
    now = int(clock().timestamp())
    try:
        if result is None:  # settled without a host result: the attempt is closed as interrupted
            journal.reconcile_attempt(directory, manifest, attempt_id=attempt_id, now=now)
        else:
            journal.finish_attempt(directory, manifest, attempt_id=attempt_id, result=lab_result(result), now=now)
            _write_new(lab_root / "observations" / f"{attempt_id}.json", result.observation.canonical_bytes)
    except BaseException:
        try:
            journal.reconcile_attempt(directory, manifest, attempt_id=attempt_id, now=now)
        except journal.JournalError:
            pass
        raise
    return last.get("after")


def main(argv=None, *, system=None, **seams) -> int:
    args = parser().parse_args(argv)
    system = system or t9.System()
    try:
        result = run_driver(args, system, **seams)
    except KeyboardInterrupt:
        print(json.dumps({"verdict": "h1-run-aborted", "reasons": ["interrupted"], "executionAuthorization": False},
                         indent=2, sort_keys=True))
        return 130
    except Refused as exc:
        print(json.dumps({"verdict": "refused", "reasons": exc.reasons, "nativeRun": False,
                          "executionAuthorization": False}, indent=2, sort_keys=True))
        return 2
    except (OSError, ValueError, t9.AttemptRefused) as exc:
        reasons = exc.reasons if isinstance(exc, t9.AttemptRefused) else [type(exc).__name__]
        print(json.dumps({"verdict": "refused", "reasons": reasons, "nativeRun": False,
                          "executionAuthorization": False}, indent=2, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["verdict"] in ("h1-run-finished", "dry-run-ready") else 2


if __name__ == "__main__":
    sys.exit(main())
