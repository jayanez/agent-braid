# SPDX-License-Identifier: AGPL-3.0-only
"""The shared session and spend ledger: caps, earmarks, concurrency, crashes, damage and the command wrapper. No host is started."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import beta_session_ledger as module
from scripts.beta_session_ledger import CAPS, EARMARKS, EUR, HOSTS, MICRO, Ledger, LedgerRefusal

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/beta_session_ledger.py"
FREE_SESSIONS = CAPS["codex"] - sum(e["codex"] for e in EARMARKS.values())
FREE_EUR = (CAPS[EUR] - sum(e[EUR] for e in EARMARKS.values())) // MICRO


class LedgerCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        environment = mock.patch.dict(os.environ, {name: "" for name in os.environ if module.paid_credentials("codex", "subscription", {name: "x"})})
        environment.start()  # the machine that runs the tests may hold credentials; an empty value counts as none
        self.addCleanup(environment.stop)
        self.path = self.directory / "ledger.jsonl"
        self.ledger = Ledger(self.path)
        self.ledger.init()

    def refused(self, code: str, call, *args, **kwargs) -> LedgerRefusal:
        with self.assertRaises(LedgerRefusal) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return caught.exception

    def free(self, host: str = "codex", purpose: str = "probe") -> str:
        return self.ledger.reserve(host, purpose, "subscription", 0)

    def paid(self, eur, purpose: str = "probe", host: str = "codex") -> str:
        return self.ledger.reserve(host, purpose, "api", eur)

    def eur(self) -> float:
        return self.ledger.summary()["eur"]["used"]

    def drop_earmarks(self) -> None:
        for purpose in EARMARKS:
            for resource in CAPS:
                self.ledger.earmark(purpose, resource, 0, release=True)


class Caps(LedgerCase):
    def test_the_caps_are_the_owners(self) -> None:
        self.assertEqual(CAPS, {"claude-code": 150, "codex": 150, "opencode": 150, "eur": 40_000_000})

    def test_session_cap_is_per_host_and_counts_every_outcome(self) -> None:
        self.drop_earmarks()
        outcomes = [*module.OUTCOMES, None]
        for index in range(150):
            session = self.free()
            if outcome := outcomes[index % len(outcomes)]:
                self.ledger.settle(session, None, outcome)
        before = self.path.read_bytes()
        self.refused("session-cap-reached", self.free)
        self.assertEqual(self.path.read_bytes(), before)
        self.free("opencode")
        sessions = self.ledger.summary()["sessions"]
        self.assertEqual({h: sessions[h]["used"] for h in HOSTS}, {"claude-code": 0, "codex": 150, "opencode": 1})

    def test_euro_cap_is_shared_by_the_hosts_and_exact(self) -> None:
        self.drop_earmarks()
        self.paid("39.9", host="codex")
        self.refused("budget-cap-reached", self.paid, "0.100001", host="opencode")
        self.paid(0.1, host="opencode")
        self.refused("budget-cap-reached", self.paid, "0.000001")
        self.assertEqual(self.eur(), 40)
        self.free()  # a subscription session costs nothing

    def test_an_overrun_stops_the_next_paid_session(self) -> None:
        self.drop_earmarks()
        self.ledger.settle(self.paid(1), "41", "completed")
        self.assertEqual(self.eur(), 41)
        self.refused("budget-cap-reached", self.paid, "0.01")


class Reservations(LedgerCase):
    def test_counts_and_charges_at_once(self) -> None:
        self.paid("0.5")
        summary = self.ledger.summary()
        self.assertEqual((summary["sessions"]["codex"]["used"], summary["sessions"]["codex"]["open"], summary["eur"]["used"]), (1, 1, 0.5))
        self.assertEqual(summary["open"][0]["id"], "s0001")

    def test_claude_code_only_by_subscription(self) -> None:
        self.refused("claude-subscription-only", self.paid, 1, host="claude-code")
        self.assertEqual(self.ledger.summary()["sessions"]["claude-code"]["used"], 0)
        self.free("claude-code")

    def test_closed_lists_and_amounts(self) -> None:
        reserve = self.ledger.reserve
        self.refused("host-unknown", reserve, "gemini", "probe", "subscription", 0)
        self.refused("purpose-unknown", reserve, "codex", "/a/path or a prompt", "subscription", 0)
        self.refused("route-unknown", reserve, "codex", "probe", "openrouter", 1)
        self.refused("worst-case-invalid", reserve, "codex", "probe", "api", 0)
        self.refused("worst-case-invalid", reserve, "codex", "probe", "subscription", 1)
        for amount in (-1, "nan", "inf", "", None, True):
            self.refused("amount-invalid", reserve, "codex", "probe", "api", amount)
        self.refused("outcome-unknown", self.ledger.settle, self.free(), None, "it said: hello")

    def test_amounts_are_rounded_up(self) -> None:
        self.assertEqual(module.micro_eur("0.0000001"), 1)
        self.assertEqual(module.micro_eur(0.1), 100_000)
        self.assertEqual(module.micro_eur("1.00000000000000000000000000000001"), 1_000_001)
        self.assertEqual(module.micro_eur("1e-400"), 1)

    def test_a_credential_that_the_host_could_bill_is_refused(self) -> None:
        claude = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "CLAUDE_CODE_USE_BEDROCK")
        other = ("OPENAI_API_KEY", "AZURE_CLIENT_SECRET", "SERVICE_PASSWORD", "CODEX_API_KEY", "OPENROUTER_API_KEY", "OPENCODE_API_KEY",
                 "HF_TOKEN", "AWS_PROFILE", "AWS_BEARER_TOKEN_BEDROCK", "GOOGLE_CLOUD_PROJECT")
        harmless = ("PATH", "AGENT_BRAID_VIEW_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_POWERSHELL_TOOL", "CODEX_ACCESS_TOKEN")
        cases = [("claude-code", "subscription", claude, other + harmless)]
        for host in ("codex", "opencode"):
            cases += [(host, "subscription", claude + other, harmless), (host, "api", claude, other + harmless)]
        for host, route, refused, allowed in cases:
            worst = 0 if route == "subscription" else "0.01"
            for name in refused:
                with self.subTest(host=host, route=route, name=name):
                    before = self.path.read_bytes()
                    error = self.refused("paid-credential", self.ledger.reserve, host, "probe", route, worst, env={name: "a-value"})
                    self.assertEqual(error.detail, name)
                    self.assertEqual(self.path.read_bytes(), before)
            with self.subTest(host=host, route=route, allowed=allowed):
                self.ledger.reserve(host, "probe", route, worst, env=dict.fromkeys(allowed, "a-value") | dict.fromkeys(refused, ""))
        with mock.patch.dict(os.environ, OPENAI_API_KEY="a-value"):
            self.refused("paid-credential", self.free)


class Settlement(LedgerCase):
    def charge(self, *args, **kwargs) -> float:
        before = self.eur()
        self.ledger.settle(self.paid(1), *args, **kwargs)
        return round(self.eur() - before, 6)

    def test_paid_sessions_stay_at_the_worst_case_without_a_trusted_cost(self) -> None:
        for reported in (None, 0, "0.2"):
            self.assertEqual(self.charge(reported, "failed"), 1)
        self.assertEqual(self.charge("1.5", "completed"), 1.5)

    def test_a_trusted_cost_replaces_the_worst_case_but_zero_is_never_trusted(self) -> None:
        self.assertEqual(self.charge("0.2", "completed", trusted=True), 0.2)
        session = self.paid(1)
        self.refused("cost-not-trustworthy", self.ledger.settle, session, 0, "completed", trusted=True)
        self.refused("cost-not-trustworthy", self.ledger.settle, session, None, "completed", trusted=True)
        self.assertEqual(self.eur(), 1.2)

    def test_a_subscription_costs_nothing_unless_a_real_charge_is_reported(self) -> None:
        self.ledger.settle(self.free("claude-code"), "1.87", "completed")
        self.assertEqual(self.eur(), 0)
        self.ledger.settle(self.free("claude-code"), "0.3", "completed", trusted=True)
        self.assertEqual(self.eur(), 0.3)

    def test_settles_once_and_only_a_known_session(self) -> None:
        session = self.free()
        self.ledger.settle(session, None, "completed")
        self.refused("session-already-settled", self.ledger.settle, session, None, "completed")
        self.refused("session-unknown", self.ledger.settle, "s0002", None, "completed")
        self.assertEqual(self.ledger.summary()["open"], [])


class Earmarks(LedgerCase):
    def test_sessions_are_kept_for_measurement_and_publication(self) -> None:
        for _ in range(FREE_SESSIONS):
            self.free()
        self.refused("sessions-earmarked", self.free)
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["free"], 0)
        for _ in range(EARMARKS["measurement"]["codex"]):
            self.free(purpose="measurement")
        self.refused("sessions-earmarked", self.free, purpose="measurement")  # what is left is for the publication
        for _ in range(EARMARKS["publication"]["codex"]):
            self.free(purpose="publication")
        self.refused("session-cap-reached", self.free, purpose="publication")
        self.free("opencode")

    def test_euros_are_kept_too(self) -> None:
        self.paid(FREE_EUR)
        self.refused("budgets-earmarked", self.paid, "0.01")
        self.paid(EARMARKS["measurement"][EUR] // MICRO, purpose="measurement")
        self.refused("budgets-earmarked", self.paid, "0.01", purpose="measurement")
        self.paid(EARMARKS["publication"][EUR] // MICRO, purpose="publication")
        self.assertEqual(self.eur(), 40)

    def test_an_earmark_is_lowered_only_by_name_and_never_above_the_cap(self) -> None:
        self.refused("earmark-release-needed", self.ledger.earmark, "measurement", "codex", 69)
        self.ledger.earmark("measurement", "codex", 0, release=True)
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["free"], 135)
        self.ledger.earmark("measurement", "codex", 135)
        self.refused("sessions-earmarked", self.free)
        self.refused("earmark-above-cap", self.ledger.earmark, "measurement", "codex", 136)
        self.refused("earmark-above-cap", self.ledger.earmark, "measurement", EUR, "36.1")
        for arguments in (("probe", "codex", 1), ("measurement", "gemini", 1), ("measurement", "codex", 1.5)):
            self.refused("earmark-invalid", self.ledger.earmark, *arguments)


class TheFile(LedgerCase):
    def test_needs_init_and_a_place_outside_the_checkout(self) -> None:
        other = Ledger(self.directory / "other.jsonl")
        self.refused("ledger-missing", other.reserve, "codex", "probe", "subscription", 0)
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ["ledger.jsonl", "ledger.jsonl.lock"])
        self.refused("ledger-directory-missing", Ledger(self.directory / "none/ledger.jsonl").init)
        self.refused("ledger-inside-repository", Ledger, ROOT / "ledger.jsonl")
        (self.directory / "clone/.git").mkdir(parents=True)
        self.refused("ledger-inside-repository", Ledger, self.directory / "clone/ledger.jsonl")
        (self.directory / "link").symlink_to(self.directory / "clone")
        self.refused("ledger-inside-repository", Ledger, self.directory / "link/ledger.jsonl")

    def test_is_append_only_private_and_holds_no_path(self) -> None:
        before = self.path.read_bytes()
        for step in (lambda: self.paid(1), lambda: self.ledger.settle("s0001", None, "failed"),
                     lambda: self.ledger.earmark("measurement", "codex", 71)):
            step()
            after = self.path.read_bytes()
            self.assertTrue(after.startswith(before) and len(after) > len(before))
            before = after
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"/Users", before)
        self.assertNotIn(os.fsencode(self.directory.name), before)

    def test_a_damaged_ledger_is_refused_and_left_as_it_is(self) -> None:
        self.paid(1)
        self.ledger.settle("s0001", None, "completed")
        good = self.path.read_bytes()
        lines = good.splitlines(keepends=True)
        damaged = {
            "empty": (b"", "ledger-corrupt"),
            "text": (b"not json\n", "ledger-corrupt"),
            "torn last line": (good[:-20], "ledger-corrupt"),
            "no final newline": (good[:-1], "ledger-corrupt"),
            "changed amount": (good.replace(b'"worstCaseMicroEur":1000000', b'"worstCaseMicroEur":1'), "ledger-corrupt"),
            "line removed": (lines[0] + lines[2], "ledger-corrupt"),
            "line repeated": (good + lines[2], "ledger-corrupt"),
            "whole last line lost": (b"".join(lines[:2]), "ledger-rolled-back"),
            "older copy": (lines[0], "ledger-rolled-back"),
        }
        for name, (data, code) in damaged.items():
            with self.subTest(name):
                self.path.write_bytes(data)
                self.refused(code, self.free)
                self.refused(code, self.ledger.settle, "s0001", None, "completed")
                self.refused(code, self.ledger.summary)
                self.refused("ledger-exists", self.ledger.init)
                self.assertEqual(self.path.read_bytes(), data)
        self.path.write_bytes(good)
        self.assertEqual(self.free(), "s0002")

    def write_chain(self, *events: dict) -> None:
        """A ledger whose chain and lock file are right, so that only the rules can refuse it."""
        lines, previous = [], "0" * 64
        for event in events:
            lines.append(module.encode(event | {"at": "2026-12-24T00:00:00Z", "previous": previous}))
            previous = module.digest(lines[-1])
        self.path.write_bytes(b"".join(line + b"\n" for line in lines))
        self.ledger.lock_path.write_text(f"{len(lines):08d} {previous}\n")

    def test_a_well_chained_ledger_with_other_rules_or_order_is_refused(self) -> None:
        init = {"type": "init", "schema": module.SCHEMA, "caps": CAPS, "earmarks": EARMARKS}
        first = {"type": "reserve", "id": "s0001", "host": "codex", "purpose": "probe", "route": "subscription", "worstCaseMicroEur": 0}
        self.write_chain(init, first)
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 1)
        cases = {
            "other caps": ("ledger-version", init | {"caps": CAPS | {"codex": 300}}),
            "other earmarks": ("ledger-version", init | {"earmarks": EARMARKS | {"publication": dict.fromkeys(CAPS, 0)}}),
            "other schema": ("ledger-version", init | {"schema": "agent-braid-beta-session-ledger/v0"}),
            "second init": ("event-order", init, first, init),
            "no init": ("event-order", first),
            "skipped id": ("session-id", init, first | {"id": "s0002"}),
            "repeated id": ("session-id", init, first, first),
        }
        for name, (code, *events) in cases.items():
            with self.subTest(name):
                self.write_chain(*events)
                before = self.path.read_bytes()
                self.assertEqual(self.refused("ledger-corrupt", self.free).detail, code)
                self.assertEqual(self.path.read_bytes(), before)

    def test_another_valid_ledger_in_its_place_is_refused(self) -> None:
        self.paid(1)
        other = Ledger(self.directory / "other.jsonl")
        other.init()
        for length in (2, 3):  # as long as the real one, and longer
            other.reserve("codex", "probe", "subscription", 0)
            self.assertEqual(len(other.path.read_bytes().splitlines()), length)
            self.path.write_bytes(other.path.read_bytes())
            self.refused("ledger-rolled-back", self.free)

    def test_a_well_chained_line_that_breaks_a_rule_is_refused(self) -> None:
        self.free()
        line = self.path.read_bytes().splitlines()[-1]
        event = json.loads(line) | {"id": "s0002", "host": "claude-code", "route": "api", "worstCaseMicroEur": 5,
                                    "previous": module.digest(line)}
        with self.path.open("ab") as file:
            file.write(module.encode(event) + b"\n")
        self.assertIn("claude-subscription-only", str(self.refused("ledger-corrupt", self.ledger.summary)))

    def test_a_line_that_this_module_would_not_write_is_refused(self) -> None:
        self.free()
        good = self.path.read_bytes()
        line = good.splitlines()[-1]
        event = json.loads(line) | {"id": "s0002", "previous": module.digest(line)}
        for name, data in (("spacing", json.dumps(event).encode()), ("extra field", module.encode(event | {"note": "/a/path"})),
                           ("local time", module.encode(event | {"at": "yesterday"}))):
            with self.subTest(name):
                self.path.write_bytes(good + data + b"\n")
                self.refused("ledger-corrupt", self.ledger.summary)
        self.path.write_bytes(good + module.encode(event) + b"\n")  # one valid line ahead of the lock file: a crash, not damage
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 2)

    def test_a_deleted_ledger_is_not_started_again(self) -> None:
        self.free()
        self.path.unlink()
        self.refused("ledger-missing", self.free)
        self.refused("ledger-exists", self.ledger.init)
        self.assertFalse(self.path.exists())

    def test_without_its_lock_file_it_is_not_used(self) -> None:
        self.free()
        self.ledger.lock_path.write_bytes(b"")
        self.refused("ledger-rolled-back", self.free)
        before = self.path.read_bytes()
        self.refused("ledger-exists", self.ledger.init)
        self.assertEqual((self.path.read_bytes(), self.ledger.lock_path.read_bytes()), (before, b""))
        self.path.write_bytes(before.splitlines(keepends=True)[0])  # cut back to a ledger with nothing counted
        self.refused("ledger-rolled-back", self.free)
        self.path.write_bytes(before)
        self.ledger.lock_path.unlink()
        self.refused("ledger-missing", self.free)

    def test_a_crash_at_any_write_loses_no_session(self) -> None:
        class Crash(BaseException):
            pass

        self.free()
        for name, counted in (("fsync", 1), ("replace", 1), ("pwrite", 2)):
            with self.subTest(name):
                with mock.patch.object(module.os, name, side_effect=Crash), self.assertRaises(Crash):
                    self.free()
                self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], counted)
        self.assertEqual(self.free(), "s0003")
        self.ledger.summary()

    def test_a_busy_lock_refuses(self) -> None:
        with mock.patch.object(module, "LOCK_SECONDS", 0.05), self.ledger._locked():
            self.refused("ledger-busy", self.free)


class Concurrency(LedgerCase):
    def test_processes_racing_for_the_last_sessions(self) -> None:
        self.drop_earmarks()
        for _ in range(130):
            self.free()
        code = ("import sys\nfrom scripts.beta_session_ledger import *\nledger = Ledger(sys.argv[1])\nsys.stdin.read()\n"
                "for _ in range(5):\n"
                "    try: print(ledger.reserve('codex', 'probe', 'subscription', 0))\n"
                "    except LedgerRefusal as error: print(error.code)\n")
        racers = [subprocess.Popen([sys.executable, "-c", code, str(self.path)], cwd=ROOT, text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE) for _ in range(8)]
        for racer in racers:
            racer.stdin.close()  # all of them start here
        lines = [line for racer in racers for line in racer.stdout.read().split()]
        for racer in racers:
            racer.stdout.close()
            self.assertEqual(racer.wait(), 0)
        self.assertEqual(sorted(x for x in lines if x.startswith("s0")), [f"s{n:04d}" for n in range(131, 151)])
        self.assertEqual(lines.count("session-cap-reached"), 20)
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 150)


class CommandLine(LedgerCase):
    def argv(self, *arguments: str) -> list[str]:
        return [sys.executable, str(SCRIPT), "--ledger", str(self.path), *arguments]

    def cli(self, *arguments: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(self.argv(*arguments), text=True, capture_output=True, env=os.environ | env, cwd=self.directory)

    def run_as(self, *command: str, host: str = "codex", route: tuple[str, ...] = ("subscription",), **env: str):
        return self.cli("run", "--host", host, "--purpose", "probe", "--route", *route, "--", *command, **env)

    def touch(self) -> tuple[str, ...]:
        return sys.executable, "-c", f"open({str(self.directory / 'started')!r}, 'w')"

    def not_started(self, done: subprocess.CompletedProcess, code: str) -> None:
        self.assertEqual((done.returncode, json.loads(done.stderr)["refused"]), (module.EXIT_REFUSED, code))
        self.assertFalse((self.directory / "started").exists())

    def test_run_passes_the_output_and_exit_code_and_settles(self) -> None:
        done = self.run_as(sys.executable, "-c", "print('hi'); raise SystemExit(5)")
        self.assertEqual((done.returncode, done.stdout), (5, "hi\n"))
        self.assertEqual(json.loads(done.stderr), {"session": "s0001", "outcome": "failed"})
        self.assertEqual(json.loads(self.run_as(*self.touch()).stderr)["outcome"], "completed")
        summary = self.ledger.summary()
        self.assertEqual((summary["sessions"]["codex"]["used"], summary["open"]), (2, []))

    def test_run_charges_a_paid_session_its_worst_case(self) -> None:
        self.assertEqual(self.run_as(*self.touch(), route=("api", "--worst-case-eur", "0.4")).returncode, 0)
        self.assertEqual(self.eur(), 0.4)

    def test_run_starts_nothing_when_refused(self) -> None:
        self.not_started(self.run_as(*self.touch(), route=("api", "--worst-case-eur", str(FREE_EUR + 1))), "budgets-earmarked")
        self.not_started(self.run_as(*self.touch(), host="claude-code", route=("api", "--worst-case-eur", "1")), "claude-subscription-only")
        for host, name in (("claude-code", "ANTHROPIC_API_KEY"), ("codex", "OPENAI_API_KEY"), ("opencode", "OPENROUTER_API_KEY")):
            done = self.run_as(*self.touch(), host=host, **{name: "not-a-key"})
            self.not_started(done, "paid-credential")
            self.assertNotIn("not-a-key", done.stderr)
            reserved = self.cli("reserve", "--host", host, "--purpose", "probe", "--route", "subscription", **{name: "not-a-key"})
            self.not_started(reserved, "paid-credential")
        self.not_started(self.run_as("no-such-command-anywhere"), "command-not-found")
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 0)
        for _ in range(FREE_SESSIONS):
            self.free()
        self.not_started(self.run_as(*self.touch()), "sessions-earmarked")
        self.path.write_bytes(b"damaged\n")
        self.not_started(self.run_as(*self.touch()), "ledger-corrupt")

    def test_run_counts_a_command_that_could_not_start(self) -> None:
        broken = self.directory / "broken"
        broken.write_bytes(b"\x00\x01")
        broken.chmod(0o700)
        done = self.run_as(str(broken))
        self.assertEqual((done.returncode, json.loads(done.stderr)["outcome"]), (module.EXIT_NOT_STARTED, "not-started"))
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 1)

    def run_here(self, *command: str) -> tuple[int, dict]:
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            code = module.run(self.ledger, "codex", "probe", "subscription", 0, command)
        return code, json.loads(stderr.getvalue())

    def test_run_reports_an_argument_that_no_process_can_get(self) -> None:
        report = {"session": "s0001", "outcome": "not-started"}
        self.assertEqual(self.run_here(*self.touch(), "a\0b"), (module.EXIT_NOT_STARTED, report))

    def test_a_signal_before_the_command_starts_keeps_it_from_starting(self) -> None:
        def reserve(*arguments):
            session = Ledger.reserve(self.ledger, *arguments)
            signal.raise_signal(signal.SIGTERM)
            return session

        with mock.patch.object(self.ledger, "reserve", reserve):
            code, report = self.run_here(*self.touch())
        self.assertEqual((code, report["outcome"]), (module.EXIT_NOT_STARTED, "not-started"))
        self.assertFalse((self.directory / "started").exists())
        self.assertEqual(self.ledger.summary()["sessions"]["codex"]["used"], 1)

    def test_a_signal_to_the_whole_group_reaches_the_command_once(self) -> None:
        code = ("import signal, time\ncount = []\nsignal.signal(signal.SIGINT, lambda *_: count.append(1))\nprint('up', flush=True)\n"
                "end = time.monotonic() + 20\nwhile not count and time.monotonic() < end: time.sleep(0.01)\n"
                "time.sleep(0.5)\nprint(len(count), flush=True)\n")
        # A shell starts its background jobs with SIGINT ignored, and the wrapper respects an ignored signal.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        wrapper = self.start_waiting(code, start_new_session=True)
        os.killpg(wrapper.pid, signal.SIGINT)
        self.assertEqual(wrapper.stdout.read(), "1\n")
        self.assertEqual(wrapper.wait(20), 0)
        self.assertEqual(json.loads(wrapper.stderr.read())["outcome"], "interrupted")  # although the exit code is 0

    def start_waiting(self, code: str = "import time; print('up', flush=True); time.sleep(60)", **options) -> subprocess.Popen:
        wrapper = subprocess.Popen(self.argv("run", "--host", "codex", "--purpose", "probe", "--route", "api", "--worst-case-eur", "1",
                                             "--", sys.executable, "-c", code), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
        self.addCleanup(wrapper.stderr.close)
        self.addCleanup(wrapper.stdout.close)
        self.assertEqual(wrapper.stdout.readline(), "up\n")
        return wrapper

    def test_a_signal_reaches_the_command_and_the_session_is_settled(self) -> None:
        wrapper = self.start_waiting()
        wrapper.send_signal(signal.SIGTERM)
        self.assertEqual(wrapper.wait(20), 128 + signal.SIGTERM)
        self.assertEqual(json.loads(wrapper.stderr.read())["outcome"], "interrupted")
        self.assertEqual(self.ledger.summary()["open"], [])

    def test_a_killed_wrapper_leaves_the_session_counted_and_charged(self) -> None:
        wrapper = self.start_waiting()
        children = subprocess.run(["pgrep", "-P", str(wrapper.pid)], text=True, capture_output=True).stdout.split()
        wrapper.kill()
        wrapper.wait(20)
        for child in children:
            os.kill(int(child), signal.SIGKILL)
        summary = self.ledger.summary()
        self.assertEqual((summary["sessions"]["codex"]["open"], summary["eur"]["used"]), (1, 1))
        self.ledger.settle("s0001", None, "interrupted")  # later, by anyone: still at its worst case
        self.assertEqual(self.eur(), 1)

    def test_run_reports_a_session_that_ran_but_was_not_settled(self) -> None:
        done = self.run_as(sys.executable, "-c", f"open({str(self.path)!r}, 'w')")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stderr), {"session": "s0001", "outcome": "completed", "notSettled": "ledger-corrupt"})

    def test_the_other_commands(self) -> None:
        self.path = self.directory / "second.jsonl"
        self.assertEqual(self.cli("init").returncode, 0)
        self.assertEqual(json.loads(self.cli("init").stderr)["refused"], "ledger-exists")
        reserved = self.cli("reserve", "--host", "opencode", "--purpose", "measurement", "--route", "api", "--worst-case-eur", "2")
        self.assertEqual(json.loads(reserved.stdout), {"session": "s0001"})
        self.assertEqual(self.cli("settle", "--id", "s0001", "--outcome", "completed", "--reported-cost-eur", "0.5", "--trusted-cost").returncode, 0)
        self.assertEqual(self.cli("earmark", "--purpose", "publication", "--eur", "5").returncode, 0)
        self.assertEqual(self.cli("earmark", "--purpose", "publication", "--host", "codex", "--sessions", "20").returncode, 0)
        summary = json.loads(self.cli("summary").stdout)
        self.assertEqual(summary["eur"], {"cap": 40, "used": 0.5, "earmarked": 28.5, "free": 11, "byPurpose": {"measurement": 0.5}})
        self.assertEqual(summary["sessions"]["codex"], {"cap": 150, "used": 0, "earmarked": 90, "free": 60, "byPurpose": {}, "open": 0})

    def test_the_ledger_path_and_the_command_are_required(self) -> None:
        for arguments in (["summary"], ["--ledger", str(self.path), "run", "--host", "codex", "--purpose", "probe", "--route", "subscription"],
                          ["--ledger", str(self.path), "earmark", "--purpose", "measurement", "--sessions", "3"]):
            with self.subTest(arguments), mock.patch("sys.stderr"), self.assertRaises(SystemExit) as caught:
                module.main(arguments)
            self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
