# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T007: private span store, derivation consent, retention and purge (procedure_006).

Each guard has a mutation control: the guard is patched out and the same test input must then
give a different, unsafe result, so a test that cannot fail is caught.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from datetime import timedelta
import errno
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import harness_journal as journal
from agent_braid import harness_otel as otel
from agent_braid import harness_otel_store as store
from agent_braid import tooling_telemetry as telemetry
from agent_braid.cli import main
from agent_braid.system_one import canonical
from tests.test_harness_journal import NOW, fixture_bytes, reservation_for
from tests.test_harness_lab import manifest_for

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_harness_task_schemas as S  # noqa: E402  (fixtures only)
from agent_braid.harness_trials import PINNED_RULE_SHA256  # noqa: E402

OTEL_ENV = {"OTEL_TRACES_EXPORTER": "otlp", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318",
            "OTEL_SDK_DISABLED": "false"}


def snapshot(root: Path) -> dict:
    if not root.exists():
        return {}
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        os.chmod(self.base, 0o700)
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.home), "AGENT_BRAID_HOME": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.spans = self.home / ".local" / "share" / "agent-braid" / "otel-spans"
        self.metrics = self.home / ".local" / "share" / "agent-braid" / "telemetry"
        self.journal = self.base / "journal"
        self.journal.mkdir(mode=0o700)
        manifest = manifest_for(fixture_bytes(str(self.base / "e"), str(self.base / "p")))
        journal.begin_attempt(self.journal, manifest, attempt_id="attempt-1",
                              reservation=reservation_for(manifest), now=NOW)
        journal.reconcile_attempt(self.journal, manifest, attempt_id="attempt-1", now=NOW + 5)
        self.trial = self.base / "trial.json"
        self.trial.write_bytes(canonical(S.trial(classificationRuleSha256=PINNED_RULE_SHA256)))

    def cli(self, *argv) -> tuple[int, dict]:
        """``trace ...`` runs the top-level group; anything else is a ``harness`` command."""
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(argv) if argv[0] == "trace" else ["harness", *argv])
        return code, json.loads(out.getvalue())

    def derive(self, *extra) -> tuple[int, dict]:
        return self.cli("trace", "derive", "--journal", str(self.journal), "--trial", str(self.trial), *extra)

    def files(self) -> list[Path]:
        return sorted(p for p in self.spans.iterdir() if p.name.endswith(".otlp.json"))


class ConsentTests(Base):
    def test_only_the_derivation_command_writes_spans(self):
        """procedure_006: default, OTEL_* and every other harness command with --telemetry local."""
        with mock.patch.dict(os.environ, OTEL_ENV):
            for argv in (("capabilities",), ("--telemetry", "local", "capabilities"),
                         ("--telemetry", "local", "evidence", str(self.base)),
                         ("--telemetry", "local", "inspect", str(self.trial)),
                         ("trace", "status"), ("trace", "purge")):
                with self.subTest(argv=argv):
                    self.cli(*argv)
                    self.assertFalse(self.spans.exists())
            code, out = self.derive()
        self.assertEqual(code, 0, out)
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual(out["conversion"]["spans"]["invoke_agent"], 2)
        [path] = self.files()
        otel.check_file(path.read_bytes())
        self.assertEqual(os.stat(self.spans).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertNotIn(b"OTEL", path.read_bytes())
        self.assertNotIn(b"127.0.0.1", path.read_bytes())

    def test_store_sits_beside_the_spec047_store_and_records_no_trace_cell(self):
        """procedure_008 (route part): the top-level `trace` group has no SPEC-047 wrapper."""
        self.assertEqual(store.default_directory().parent, telemetry.default_directory().parent)
        self.assertNotEqual(store.default_directory(), telemetry.default_directory())
        code, _ = self.cli("trace", "derive", "--journal", str(self.journal))
        self.assertEqual(code, 0)
        self.assertFalse(self.metrics.exists())  # no harness-trace cell, store never opened
        self.cli("--telemetry", "local", "capabilities")
        self.assertTrue(self.metrics.exists())  # control: the wrapper does record other commands
        report = telemetry.Store().report()
        self.assertNotIn("harness-trace", json.dumps(report))

    def test_skills_cannot_enable_derivation(self):
        root = Path(__file__).resolve().parent.parent / "integrations"
        for path in root.rglob("SKILL.md"):  # a skill may name the command, never run it
            self.assertNotRegex(path.read_text(), r'"<bundledCli>"\s+trace\b', path)

    def test_derivation_never_changes_its_sources(self):
        before = snapshot(self.journal) | {"trial": self.trial.read_bytes()}
        self.assertEqual(self.derive()[0], 0)
        self.assertEqual(snapshot(self.journal) | {"trial": self.trial.read_bytes()}, before)

    def test_host_otlp_and_unknown_records_are_refused_without_a_store_write(self):
        """procedure_013 (input part): a host OTLP document is not a harness record."""
        host = self.base / "host.json"
        host.write_bytes(canonical({"resourceSpans": [{"resource": {"attributes": []}}]}))
        for flag in ("--trial", "--observation"):
            with self.subTest(flag=flag):
                code, out = self.cli("trace", "derive", "--journal", str(self.journal), flag, str(host))
                self.assertEqual((code, out["reason"]), (2, "invalid-input"))
                self.assertFalse(self.spans.exists())
        code, out = self.cli("trace", "derive")
        self.assertEqual((code, out["reason"]), (2, "no-input"))


class StoreGuardTests(Base):
    def test_identical_derivation_is_stored_once(self):
        self.derive()
        code, out = self.derive()
        self.assertEqual(code, 0)
        self.assertFalse(out["stored"]["created"])
        self.assertEqual(len(self.files()), 1)

    def test_unsafe_store_refuses_and_counts_the_loss(self):
        """REQ-009: a store failure is a counted loss, never silent; mutation: guard removed."""
        self.spans.parent.mkdir(parents=True, mode=0o700)
        self.spans.mkdir(mode=0o755)
        code, out = self.derive()
        self.assertEqual((code, out["reason"]), (2, "store-unsafe"))
        self.assertEqual(out["loss"], {"spans": 2, "files": 1})
        self.assertIs(out["executionAuthorization"], False)
        with mock.patch.object(store, "_safe", lambda path, directory=False: Path(path)):
            self.assertEqual(self.derive()[0], 0)  # control: without the guard it writes

    def test_repository_ancestor_and_symlinks_are_refused(self):
        repo = self.base / "repo"
        (repo / ".git").mkdir(parents=True)
        os.symlink(self.base / "elsewhere", self.base / "link")
        for directory in (repo / "spans", self.base / "link" / "spans"):
            with self.subTest(directory=directory):
                with self.assertRaises(store.StoreError) as caught:
                    store.SpanStore(directory).write(self.valid())
                self.assertEqual(caught.exception.reason, "store-unsafe")

    def valid(self, marker: str = "x") -> bytes:
        """A pinned, empty span file; distinct markers give distinct bytes."""
        return otel.serialize([], service_version="0.1.0+" + sha256(marker.encode()).hexdigest()[:8])

    def test_unknown_or_unpinned_files_are_refused(self):
        target = store.SpanStore(self.spans)
        with self.assertRaises(store.StoreError) as caught:
            target.write(b'{"resourceSpans":[]}\n')
        self.assertEqual(caught.exception.reason, "invalid-span-file")
        target.write(self.valid())
        (self.spans / "notes.txt").write_text("x")
        os.chmod(self.spans / "notes.txt", 0o600)
        for call in (lambda: target.write(self.valid("y")), target.summary):
            with self.assertRaises(store.StoreError) as caught:
                call()
            self.assertEqual(caught.exception.reason, "store-unsafe")

    def test_size_bounds(self):
        target = store.SpanStore(self.spans)
        with self.assertRaises(store.StoreError) as caught:
            target.write(b" " * (store.MAX_FILE_BYTES + 1))
        self.assertEqual(caught.exception.reason, "span-file-too-large")
        target.write(self.valid())
        with mock.patch.object(store, "MAX_STORE_BYTES", len(self.valid()) + 1):
            with self.assertRaises(store.StoreError) as caught:
                target.write(self.valid("y"))
            self.assertEqual(caught.exception.reason, "store-full")
        with mock.patch.object(store, "MAX_FILES", 1):
            with self.assertRaises(store.StoreError) as caught:
                target.write(self.valid("y"))
            self.assertEqual(caught.exception.reason, "store-full")
        self.assertTrue(target.write(self.valid("y"))["created"])  # control: same input, bound lifted

    def test_retention_on_write_and_read_only_summary(self):
        target = store.SpanStore(self.spans)
        old = telemetry.today() - timedelta(days=store.RETENTION_DAYS)
        with mock.patch.object(store, "_today", return_value=old):
            target.write(self.valid("old"))
        before = snapshot(self.spans)
        summary = target.summary()
        self.assertEqual((summary["files"], summary["expiredFiles"]), (1, 1))
        self.assertEqual(snapshot(self.spans), before)  # read-only: nothing removed
        out = target.write(self.valid("new"))
        self.assertEqual(out["expiredRemoved"], 1)
        self.assertEqual(target.summary()["expiredFiles"], 0)
        with mock.patch.object(store, "_today", return_value=old + timedelta(days=1)):
            target.write(self.valid("edge"))  # day 30 of 30 is kept
        with mock.patch.object(store, "_today", return_value=old):
            target.write(self.valid("old2"))
        with mock.patch.object(store, "_expired", return_value=False):  # control: guard removed
            self.assertEqual(target.write(self.valid("z"))["expiredRemoved"], 0)
        self.assertEqual(target.summary()["expiredFiles"], 1)
        self.assertEqual(target.write(self.valid("w"))["expiredRemoved"], 1)

    def test_absent_store_summary_creates_nothing(self):
        self.assertEqual(store.SpanStore(self.spans).summary()["present"], False)
        self.assertFalse(self.spans.exists())

    def test_disk_full_is_a_counted_loss_and_leaves_no_temp_file(self):
        def full(*args, **kwargs):
            raise OSError(28, "No space left on device")
        with mock.patch.object(store.os, "fsync", full):
            code, out = self.derive()
        self.assertEqual((code, out["reason"], out["loss"]["spans"]), (2, "store-write-failed", 2))
        self.assertEqual([p.name for p in self.spans.iterdir()], ["store.lock"])

    def test_purge_removes_local_files_only(self):
        self.derive()
        code, out = self.cli("trace", "purge")
        self.assertEqual(code, 0)
        self.assertEqual(out["purge"], {"removedFiles": 1, "externalCopies": "not-removed"})
        self.assertEqual(self.files(), [])
        self.assertTrue(self.journal.exists() and self.trial.exists())

    def test_status_reports_counts(self):
        self.derive()
        code, out = self.cli("trace", "status")
        self.assertEqual(code, 0)
        today = telemetry.today().isoformat()
        self.assertEqual(out["store"]["filesPerDay"], {today: 1})
        self.assertIs(out["executionAuthorization"], False)
        self.assertNotIn(str(self.base), json.dumps(out))
        self.assertEqual(out["store"]["droppedAttributes"],
                         store._dropped(self.files()[0].read_bytes()))


class StoreLocationTests(Base):
    """The span store follows AGENT_BRAID_HOME with the SPEC-047 store, so an isolated script reaches no data of the user."""

    def test_the_variable_moves_the_store_into_a_private_home(self):
        other = self.base / "other home"
        with mock.patch.dict(os.environ, {"AGENT_BRAID_HOME": str(other)}):
            self.assertEqual(self.derive()[0], 0)
            self.assertEqual(len(list((other / "otel-spans").glob("*.otlp.json"))), 1)
        self.assertEqual(other.stat().st_mode & 0o777, 0o700)  # or the registry would refuse this home
        self.assertFalse(self.spans.exists())

    def test_a_variable_that_is_not_an_absolute_path_is_refused_and_never_means_the_fixed_place(self):
        for value in (".", "state"):
            with self.subTest(value), mock.patch.dict(os.environ, {"AGENT_BRAID_HOME": value}):
                with self.assertRaises(store.StoreError) as caught:
                    store.default_directory()
                self.assertEqual(caught.exception.reason, "store-unsafe")
                self.assertNotEqual(self.derive()[0], 0)
        self.assertFalse(self.spans.exists())


class LossAndControlTests(Base):
    """REQ-009 loss paths and the remaining guard mutation controls."""

    def valid(self, marker: str = "x") -> bytes:
        return otel.serialize([], service_version="0.1.0+" + sha256(marker.encode()).hexdigest()[:8])

    def test_unavailable_and_busy_stores_are_counted_losses(self):
        def broken(*args, **kwargs):
            raise OSError(13, "Permission denied")
        with mock.patch.object(Path, "mkdir", broken):
            code, out = self.derive()
        self.assertEqual((code, out["reason"], out["loss"]), (2, "store-unavailable", {"spans": 2, "files": 1}))
        import fcntl
        self.assertEqual(self.derive()[0], 0)
        lock = os.open(self.spans / "store.lock", os.O_RDWR)
        self.addCleanup(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX)
        code, out = self.cli("trace", "derive", "--trial", str(self.trial))
        self.assertEqual((code, out["reason"], out["loss"]["spans"]), (2, "store-busy", 1))

    def test_unlink_failure_refuses_as_json_not_a_traceback(self):
        self.derive()
        with mock.patch.object(Path, "unlink", side_effect=OSError(1, "nope")):
            code, out = self.cli("trace", "purge")
        self.assertEqual((code, out["reason"]), (2, "store-unavailable"))
        self.assertIs(out["executionAuthorization"], False)

    def test_purge_checks_every_name_before_deleting(self):
        self.derive()
        (self.spans / "notes.txt").write_text("x")
        code, out = self.cli("trace", "purge")
        self.assertEqual((code, out["reason"]), (2, "store-unsafe"))
        self.assertEqual(len(self.files()), 1)

    def test_guard_controls_for_repository_and_file_checks(self):
        repo = self.base / "repo"
        (repo / ".git").mkdir(parents=True)
        with mock.patch.object(store, "_safe", lambda path, directory=False: Path(path)):
            store.SpanStore(repo / "spans").write(self.valid())  # control: unsafe place accepted
        with mock.patch.object(otel, "check_file", lambda data: None):
            store.SpanStore(self.spans).write(b'{"resourceSpans":[]}\n')  # control: unpinned accepted

    def test_stale_temp_file_is_removed_on_write(self):
        target = store.SpanStore(self.spans)
        target.write(self.valid())
        stale = self.spans / (".tmp-" + "0" * 32)
        stale.write_bytes(b"partial")
        os.chmod(stale, 0o600)
        target.write(self.valid("y"))
        self.assertFalse(stale.exists())

    def test_rename_done_but_directory_fsync_failed_is_stored_not_lost(self):
        real = os.fsync
        calls = []

        def fsync(fd):
            calls.append(fd)
            if len(calls) == 2:
                raise OSError(5, "I/O error")
            return real(fd)
        with mock.patch.object(store.os, "fsync", fsync):
            out = store.SpanStore(self.spans).write(self.valid())
        self.assertEqual((out["created"], out["durable"]), (True, False))

    def test_oversize_input_has_an_input_reason(self):
        big = self.base / "big.json"
        big.write_bytes(b" " * (store.MAX_RECORD_BYTES + 1))
        code, out = self.cli("trace", "derive", "--trial", str(big))
        self.assertEqual((code, out["reason"]), (2, "input-too-large"))


class GuardTests(Base):
    """SPEC-086 T010: remaining guards across the trace commands, each with a mutation control."""

    def trace(self, *argv) -> tuple[int, dict]:
        return self.cli("trace", *argv)

    def all_commands(self):
        """Every trace command once, against a refusing loopback port (no listener)."""
        with socket.socket() as probe:  # a free loopback port with no listener
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        return [self.derive(), self.trace("status"),
                self.trace("export", "--endpoint", f"http://127.0.0.1:{port}/v1/traces"),
                self.trace("export", "--endpoint", "http://localhost:4318/"),
                self.trace("derive"), self.trace("purge")]

    def test_every_result_success_or_refusal_has_false_execution_authorization(self):
        """procedure_014 and procedure_016: no result authorizes execution."""
        results = self.all_commands()
        self.assertEqual({code for code, _ in results}, {0, 2})
        for _, out in results:
            self.assertIs(out["executionAuthorization"], False)
        # Mutation control: a command value claiming authority is overridden, never passed on.
        with mock.patch.object(store, "_dispatch", return_value={"executionAuthorization": True}):
            self.assertIs(self.trace("status")[1]["executionAuthorization"], False)

    def test_no_promotion_or_grant_is_written_or_called(self):
        """procedure_016: snapshot plus a spy on every registry mutation."""
        from agent_braid import harness_promotion
        called = []
        spies = [mock.patch.object(harness_promotion.ProfileRegistry, name,
                                   lambda *a, _n=name, **k: called.append(_n))
                 for name in ("record", "begin", "commit")]
        for spy in spies:
            spy.start()
            self.addCleanup(spy.stop)
        before = snapshot(self.base / "journal")
        self.all_commands()
        self.assertEqual(called, [])
        self.assertEqual(snapshot(self.base / "journal"), before)
        # Mutation control: a trace command that touched the registry would be caught.
        real = store.derive
        with mock.patch.object(store, "derive", lambda **k: (
                harness_promotion.ProfileRegistry.record(None), real(**k))[1]):
            self.derive()
        self.assertEqual(called, ["record"])

    def test_dashboard_and_score_inputs_are_refused(self):
        """procedure_016: a dashboard or score document is not a harness record."""
        for name, value in (("dashboard", {"panels": [], "verdict": "promote"}),
                            ("score", {"score": 0.97, "candidateSha256": "a" * 64})):
            path = self.base / f"{name}.json"
            path.write_bytes(canonical(value))
            for flag in ("--trial", "--observation"):
                with self.subTest(name=name, flag=flag):
                    code, out = self.cli("trace", "derive", "--journal", str(self.journal), flag, str(path))
                    self.assertEqual((code, out["reason"]), (2, "invalid-input"))
        self.assertFalse(self.spans.exists())

    def test_host_exporter_configuration_is_never_written(self):
        """procedure_013: fake Claude Code and Codex configurations stay byte-identical."""
        claude, codex = self.home / ".claude" / "settings.json", self.home / ".codex" / "config.toml"
        for path, text in ((claude, '{"env": {}}'), (codex, "model = 'x'\n")):
            path.parent.mkdir(mode=0o700)
            path.write_text(text)
        def host_configs():
            return snapshot(self.home / ".claude") | snapshot(self.home / ".codex")
        before = host_configs()
        with mock.patch.dict(os.environ, OTEL_ENV):
            self.all_commands()
        self.assertEqual(host_configs(), before)
        # Mutation control: a trace command that wrote host exporter settings would be caught.
        real = store.derive
        with mock.patch.object(store, "derive", lambda **k: (
                claude.write_text('{"env": {"OTEL_TRACES_EXPORTER": "otlp"}}'), real(**k))[1]):
            self.derive()
        self.assertNotEqual(host_configs(), before)

    def test_spec047_store_is_unchanged_by_every_trace_command(self):
        """procedure_008: SPEC-047 bytes identical with trace emission on; no span id or hash inside."""
        telemetry.Store().record("cli", "analyze", "ok", 2)
        report = telemetry.Store().report()["rows"]  # SPEC-047's own read commits; snapshot after
        before = snapshot(self.metrics)
        self.all_commands()
        self.derive()  # all_commands ends with purge; leave one span file on disk to inspect
        self.assertEqual(snapshot(self.metrics), before)
        self.assertEqual(telemetry.Store().report()["rows"], report)
        data = b"".join(snapshot(self.metrics).values())
        [span_file] = self.files()
        for span in json.loads(span_file.read_bytes())["resourceSpans"][0]["scopeSpans"][0]["spans"]:
            self.assertNotIn(span["spanId"].encode(), data)
            self.assertNotIn(span["traceId"].encode(), data)
        self.assertNotIn(b"harness-trace", data)

    def test_a_fixed_v4_batch_gives_the_same_store_and_export_with_and_without_spans(self):
        """procedure_008: the same v4 batch, with emission on and off, through merge, report and export."""
        prefix = {"day": telemetry.today().isoformat(), "surface": "cli", "operation": "harness-evidence", "outcome": "ok"}
        fixed = canonical({"schema": "agent-braid-local-telemetry-batch/v4",
                           "batchId": "5f0c1f6e-3a53-4d0e-9a51-0f6f0f0a8086",
                           "rows": [{**prefix, "metric": "calls", "bucket": "all", "count": 3},
                                    {**prefix, "metric": "duration", "bucket": "le-10ms", "count": 3}]})
        results = []
        for emission in (False, True):
            home = self.base / f"emission-{emission}"
            home.mkdir(mode=0o700)
            batch, exported = home / "batch.json", home / "exported.json"
            batch.write_bytes(fixed)
            with mock.patch.dict(os.environ, {"HOME": str(home)}):
                step = self.derive if emission else (lambda: None)
                step()
                merged = telemetry.Store().merge(batch)
                step()
                # A command of the harness with SPEC-047 consent; its duration is fixed to keep the cells equal.
                with mock.patch.object(telemetry.time, "perf_counter", return_value=1.0):
                    self.cli("--telemetry", "local", "capabilities")
                step()
                rows = telemetry.Store().report()["rows"]
                self.assertEqual(telemetry.Store().export(exported)["status"], "exported")
                self.assertEqual(store.default_directory().exists(), emission)
                if emission:
                    [spans] = store.default_directory().glob("*.otlp.json")
                    ids = [span[key] for span in json.loads(spans.read_bytes())["resourceSpans"][0]["scopeSpans"][0]["spans"]
                           for key in ("spanId", "traceId")]
                    kept = b"".join(snapshot(telemetry.default_directory()).values()) + exported.read_bytes()
                    self.assertEqual([value for value in ids if value.encode() in kept], [])
                    self.assertNotIn(b"harness-trace", kept)
            self.assertEqual(batch.read_bytes(), fixed)
            value = json.loads(exported.read_bytes())
            value.pop("batchId")
            results.append((merged, rows, value))
        self.assertEqual(results[0], results[1])
        self.assertEqual({row["operation"] for row in results[1][1]}, {"harness-evidence", "harness-capabilities"})
        self.assertEqual({row["day"] for row in results[1][1]}, {prefix["day"]})  # whole days only

    def test_unknown_pin_in_the_store_is_refused_by_status_and_export(self):
        """procedure_003 at the store boundary; control: with the pin check off it is accepted."""
        self.derive()
        [path] = self.files()
        raw = path.read_bytes().replace(otel.PIN_ID.encode(), b"otel-semconv-genai-v9.9.9")
        os.unlink(path)
        bad = path.with_name(path.name[:11] + sha256(raw).hexdigest() + store.SPAN_SUFFIX)
        bad.write_bytes(raw)
        os.chmod(bad, 0o600)
        code, out = self.trace("status")
        self.assertEqual((code, out["reason"]), (2, "store-unsafe"))
        with mock.patch.object(otel, "check_file", lambda data: None):
            self.assertEqual(self.trace("status")[0], 0)


class NoninterferenceTests(Base):
    """SPEC-086 T011 (REQ-009 / SC-010, procedure_010): span-write faults never change harness results."""

    def setUp(self):
        super().setUp()
        from tests.test_harness_manifest import make_manifest
        self.manifest = self.base / "manifest.json"
        self.manifest.write_bytes(canonical(make_manifest()))
        self.spec = Path(__file__).resolve().parent.parent / "specs" / "086-harness-otel-telemetry"

    def harness_runs(self) -> list:
        """Harness commands that read real records and succeed, plus one under --telemetry local."""
        runs = []
        for argv in (["capabilities"], ["--telemetry", "local", "capabilities"],
                     ["inspect", str(self.manifest)], ["validate", str(self.manifest)],
                     ["evidence", str(self.spec)]):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["harness", *argv])
            runs.append((tuple(argv), code, out.getvalue(), err.getvalue()))
        return runs

    def sources(self) -> dict:
        return snapshot(self.journal) | {"trial": self.trial.read_bytes()}

    def faults(self):
        @contextmanager
        def unsafe():
            self.spans.mkdir(parents=True, exist_ok=True)
            os.chmod(self.spans, 0o755)
            try:
                yield
            finally:
                os.chmod(self.spans, 0o700)
        full = OSError(errno.ENOSPC, "No space left on device")
        return [("full-disk", "store-write-failed", lambda: mock.patch.object(store.os, "fsync", side_effect=full)),
                ("unsafe-store", "store-unsafe", unsafe),
                ("oversize", "span-file-too-large", lambda: mock.patch.object(store, "MAX_FILE_BYTES", 10)),
                ("no-locks", "store-unavailable",
                 lambda: mock.patch("fcntl.flock", side_effect=OSError(errno.ENOLCK, "No locks available")))]

    def check_faults(self, subtests: bool = True) -> None:
        baseline = self.harness_runs()  # emission-off run: no span store exists
        self.assertFalse(self.spans.exists())
        self.assertTrue(all(code == 0 for _, code, _, _ in baseline))
        before = self.sources()
        for name, reason, fault in self.faults():
            with self.subTest(fault=name) if subtests else nullcontext():
                with fault():
                    code, out = self.derive()
                self.assertEqual((code, out["reason"]), (2, reason))
                self.assertEqual(out["loss"], {"spans": 2, "files": 1})  # counted, never silent
                self.assertIs(out["executionAuthorization"], False)
                self.assertEqual(self.sources(), before)
                self.assertEqual(self.harness_runs(), baseline)

    def test_faults_change_no_source_record_or_harness_result_and_every_loss_is_counted(self):
        self.check_faults()

    def test_harness_results_equal_with_and_without_span_files(self):
        baseline = self.harness_runs()
        self.assertEqual(self.derive()[0], 0)
        self.assertTrue(self.files())
        self.assertEqual(self.harness_runs(), baseline)

    def test_mutation_controls(self):
        """Each guard the fault test relies on, broken in turn, makes that test fail."""
        real_write, real_derive = store.SpanStore.write, store.derive

        def swallowing(self_, data):  # a write fault reported as success
            try:
                return real_write(self_, data)
            except store.StoreError:
                return {"file": None, "created": False}

        def touching_journal(**kwargs):  # a derivation that changes a source record
            (self.journal / "attempt-1.start.json").write_bytes(b"{}")
            return real_derive(**kwargs)
        from agent_braid import harness_cli

        real_capabilities = harness_cli._capabilities

        def spans_change_capabilities():  # a harness command that sees span files
            value = real_capabilities()
            return dict(value, spans=self.spans.exists())
        for name, patcher in (("loss reported as success", mock.patch.object(store.SpanStore, "write", swallowing)),
                              ("harness output changed", mock.patch.object(
                                  harness_cli, "_capabilities", spans_change_capabilities)),
                              ("source record changed", mock.patch.object(store, "derive", touching_journal))):
            with self.subTest(mutation=name), patcher:
                with self.assertRaises((AssertionError, KeyError)):
                    self.check_faults(subtests=False)
            if self.spans.exists():
                os.chmod(self.spans, 0o700)
                store.SpanStore(self.spans).purge()
        # The last mutation leaves a corrupt journal; it is the final one on purpose.


if __name__ == "__main__":
    unittest.main()
