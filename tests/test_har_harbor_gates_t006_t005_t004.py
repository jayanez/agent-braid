# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T006, T005 and T004 (procedure_006, procedure_005, procedure_004) and the trial image.

Every test is offline: fake command runners and a fake control endpoint stand in for Docker
and Harbor. Nothing here builds an image, runs a container, authenticates, calls a model or
reads quota. Each pure check is shown to refuse its mutation controls, a precondition failure
is shown to record nothing (so it cannot close the substrate under OD-6), and each committed
``planned`` record is shown to equal the plan the current code would write (a frozen plan).
"""
from __future__ import annotations

import contextlib
import copy
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest import mock
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import har_harbor_gates as gates  # noqa: E402
from tests import spec065_records  # noqa: E402

DOCKERFILE = (gates.IMAGE_DIR / "Dockerfile").read_text(encoding="utf-8")
NONCE = "0123456789abcdef0123456789abcdef"
NOW = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)
LATER = gates.GATE_ORDER[1:]


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def reading(moment: datetime, five_hour=5, weekly=20, extra=False) -> dict:
    return {"source": "operator-typed-usage", "observedAt": stamp(moment), "fiveHourPercent": five_hour,
            "weeklyPercent": weekly, "extraUsageEnabled": extra}


def readings(account="owner-plan-1", post=None, **pre_changes) -> dict:
    pre = reading(NOW - timedelta(minutes=2))
    pre.update(pre_changes)
    after = reading(NOW - timedelta(minutes=1))
    after.update(post or {})
    return {"credentialAccount": account, "cohort": {"unitsUsed": 0, "cohortWeeklyPercent": 0},
            "pre": {"account": account, "reading": pre}, "post": {"account": account, "reading": after}}


def inspect_info(**changes) -> dict:
    labels = dict(gates.expected_image_labels(gates.PINS), **{"org.opencontainers.image.version": "24.04"})
    info = {"Id": "sha256:" + "c" * 64, "Os": "linux", "Architecture": "arm64",
            "Config": {"Labels": labels, "Env": ["PATH=/usr/local/bin:/usr/bin"]}}
    info.update(changes)
    return info


def probe_lines(phase: str, nonce: str = NONCE, overrides=None) -> str:
    lines = []
    for name, address, port, host in gates.T006_TARGETS:
        connect = gates.T006_EXPECT[phase][name] == "connect"
        line = {"phase": phase, "probe": name, "address": address, "port": port, "host": host, "nonce": nonce,
                "exit": 0, "status": "HTTP/1.1 204 No Content" if connect else ""}
        line.update((overrides or {}).get(name, {}))
        lines.append(json.dumps(line))
    return "\n".join(lines) + "\n"


def good_hits(nonce: str = NONCE) -> list:
    return [f"/t006/{phase}/host-control/{nonce}" for phase in ("install", "agent")]


def passed_evidence(directory: Path, *gate_ids, pins=None) -> dict:
    """Records for every gate: the named ones passed for today's inputs, the others planned."""
    hashes = gates.current_input_hashes(gates.PINS if pins is None else pins)
    paths = {}
    for gate in gates.GATE_ORDER:
        paths[gate] = directory / f"{gate}-record.json"
        record = {"status": "passed" if gate in gate_ids else "planned"}
        if gate in hashes:
            record[gates.HASH_FIELD[gate]] = hashes[gate]()
        paths[gate].write_text(json.dumps(record))
    return paths


class FakeEndpoint:
    def __init__(self):
        self.hits = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class HarborRunner:
    """Answers the harbor version and `docker image inspect`, and fakes one Harbor job that writes
    probe output where Harbor 0.27.0 keeps it (trial/agent and trial/verifier)."""

    def __init__(self, endpoint, info=None, outputs=None, hits=None, harbor_error=None, version=None):
        self.endpoint, self.calls = endpoint, []
        self.info = inspect_info() if info is None else info
        self.outputs = {p: probe_lines(p) for p in gates.T006_PHASES} if outputs is None else outputs
        self.hits = good_hits() if hits is None else hits
        self.harbor_error = harbor_error
        self.version = gates.PINS["harbor"]["version"] if version is None else version

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        if argv[0].endswith("python") and "importlib.metadata" in argv[-1]:
            if isinstance(self.version, Exception):
                raise self.version
            return self.version
        if argv[:3] == ["docker", "image", "inspect"]:
            if isinstance(self.info, Exception):
                raise self.info
            return json.dumps(self.info)
        if argv[0] == "env":
            trial = Path(argv[argv.index("--jobs-dir") + 1]) / argv[argv.index("--job-name") + 1] / "trial-1"
            for phase, text in self.outputs.items():
                folder = trial / ("verifier" if phase == "verifier" else "agent")
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"probe-{phase}.jsonl").write_text(text)
            self.endpoint.hits.extend(self.hits)
            if self.harbor_error:
                raise gates.GateError(self.harbor_error)
            return ""
        raise AssertionError(f"unexpected command {argv}")

    def harbor_ran(self):
        return any(call[0] == "env" for call in self.calls)


class ImageRecipeTests(unittest.TestCase):
    def test_committed_recipe_passes(self):
        self.assertEqual(gates.image_recipe_problems(DOCKERFILE, gates.PINS), [])

    def test_recipe_mutations_refuse(self):
        digest = gates.claude_pin(gates.PINS)["artifactDigest"]
        mutations = {
            "floating base": DOCKERFILE.replace(gates.PINS["images"][0], "ubuntu:24.04"),
            "other base digest": DOCKERFILE.replace("562111b8", "662111b8", 1),
            "second stage": DOCKERFILE + "FROM ubuntu:24.04\n",
            "no checksum": DOCKERFILE.replace(f"--checksum={digest} ", ""),
            "wrong checksum": DOCKERFILE.replace(f"--checksum={digest}", "--checksum=sha256:" + "0" * 64),
            "other version": DOCKERFILE.replace("releases/2.1.333/", "releases/2.1.334/"),
            "x64 binary": DOCKERFILE.replace("linux-arm64/claude", "linux-x64/claude"),
            "installer": DOCKERFILE + "RUN curl -fsSL https://downloads.claude.ai/claude-code-releases/bootstrap.sh | bash\n",
            "package manager": DOCKERFILE + "RUN apt-get update\n",
            "secret env": DOCKERFILE + "ENV ANTHROPIC_API_KEY=sk-test\n",
            "copied file": DOCKERFILE + "COPY credentials.json /root/\n",
            "label changed": DOCKERFILE.replace('claude-code.version="2.1.333"', 'claude-code.version="2.1.334"'),
            "no in-image checksum": DOCKERFILE.replace("sha256sum -c -", "true"),
            "no version check": DOCKERFILE.replace("grep -q '^2\\.1\\.333 '", "true"),
            "latest": DOCKERFILE.replace("2.1.333/linux-arm64", "latest/linux-arm64"),
            "credential written by a second RUN": DOCKERFILE + (
                "RUN mkdir -p /root/.claude && echo '{\"claudeAiOauth\":{\"accessToken\":\"sk-ant-oat01-"
                + "A" * 30 + "\"}}' > /root/.claude/.credentials.json\n"),
            "checks only in a comment": DOCKERFILE.replace(
                "    && echo \"98fbb", "    # && echo \"98fbb").replace(
                "    && DISABLE_AUTOUPDATER=1", "    # && DISABLE_AUTOUPDATER=1"),
        }
        for name, text in mutations.items():
            self.assertNotEqual(gates.image_recipe_problems(text, gates.PINS), [], name)

    def test_built_image_check(self):
        self.assertEqual(gates.image_inspect_problems(inspect_info(), gates.PINS), [])
        labels = gates.expected_image_labels(gates.PINS)
        bad = {
            "x86": inspect_info(Architecture="amd64"),
            "no id": inspect_info(Id="latest"),
            "label": inspect_info(Config={"Labels": {}, "Env": []}),
            "token env": inspect_info(Config={"Labels": labels, "Env": ["CLAUDE_CODE_OAUTH_TOKEN=x"]}),
            "token value": inspect_info(Config={"Labels": labels, "Env": ["X=sk-ant-oat01-" + "A" * 30]}),
        }
        for name, info in bad.items():
            self.assertNotEqual(gates.image_inspect_problems(info, gates.PINS), [], name)
        self.assertNotEqual(gates.image_inspect_problems([], gates.PINS), [])


class NetworkPolicyTests(unittest.TestCase):
    def test_committed_policy_is_req006_under_od3a(self):
        self.assertEqual(gates.task_policy_problems(gates.T006_TASK), [])
        self.assertEqual(gates.T006_TASK["agent"]["allowed_hosts"], [gates.T006_CONTROL_HOST])

    def test_rendered_task_toml_is_the_policy(self):
        parsed = tomllib.loads(gates.render_task_toml(gates.T006_TASK))
        self.assertEqual({k: v for k, v in parsed.items() if k in gates.T006_TASK}, gates.T006_TASK)

    def test_policy_mutations_refuse(self):
        def mutate(change):
            task = copy.deepcopy(gates.T006_TASK)
            change(task)
            return task
        mutations = {
            "install no-network": lambda t: t["environment"].update(network_mode="no-network"),
            "agent public": lambda t: t["agent"].update(network_mode="public"),
            "provider host added": lambda t: t["agent"]["allowed_hosts"].append("api.anthropic.com"),
            "wildcard": lambda t: t["agent"].update(allowed_hosts=["*.anthropic.com"]),
            "empty allowlist": lambda t: t["agent"].update(allowed_hosts=[]),
            "verifier public": lambda t: t["verifier"].update(network_mode="public"),
            "verifier allowlist": lambda t: t["verifier"].update(network_mode="allowlist"),
            "verifier environment": lambda t: t["verifier"].update(environment={"network_mode": "public"}),
            "steps": lambda t: t.update(steps=[{}]),
            "unverified image": lambda t: t["environment"].update(docker_image="ubuntu:24.04"),
            "legacy internet flag": lambda t: t["environment"].update(allow_internet=True),
            "extra hosts": lambda t: t["agent"].update(extra_allowed_hosts=["example.com"]),
            "agent section missing": lambda t: t.pop("agent"),
        }
        for name, change in mutations.items():
            self.assertNotEqual(gates.task_policy_problems(mutate(change)), [], name)
        self.assertNotEqual(gates.task_policy_problems("not a mapping"), [])

    def test_harbor_command_check(self):
        environ = {"PATH": "/usr/bin", "HOME": "/h", "ANTHROPIC_API_KEY": "sk-ant-x", "DOCKER_CONTEXT": "desktop"}
        argv = gates.harbor_argv("/h/harbor", Path("/w"), "t006-x", environ)
        self.assertEqual(gates.harbor_argv_problems(argv), [])
        self.assertEqual(argv[:2], ["env", "-i"])
        self.assertFalse(any(a.startswith("ANTHROPIC_") for a in argv), "a shell credential reached Harbor")
        for flag in gates.HARBOR_FORBIDDEN_FLAGS:
            self.assertNotEqual(gates.harbor_argv_problems(argv + [flag, "x"]), [], flag)
        self.assertNotEqual(gates.harbor_argv_problems(argv + ["--allow-agent-host=api.anthropic.com"]), [])
        swapped = [("--n-attempts", "2"), ("--env", "modal"), ("--agent-import-path", "x:Y"), ("--n-concurrent", "4")]
        for flag, value in swapped:
            changed = list(argv)
            changed[changed.index(flag) + 1] = value
            self.assertNotEqual(gates.harbor_argv_problems(changed), [], flag)
        self.assertNotEqual(gates.harbor_argv_problems([a for a in argv if a != "-i"]), [])
        self.assertNotEqual(gates.harbor_argv_problems(argv[:2] + ["ANTHROPIC_API_KEY=x"] + argv[2:]), [])
        self.assertNotEqual(gates.harbor_argv_problems(argv + ["--n-attempts", "1"]), [])
        self.assertNotEqual(gates.harbor_argv_problems(["harbor", "jobs"]), [])

    def test_task_files_carry_the_nonce_and_every_target(self):
        files = gates.t006_task_files(NONCE)
        self.assertEqual(sorted(files), ["instruction.md", "task.toml", "tests/probe.sh", "tests/test.sh"])
        for name, address, port, host in gates.T006_TARGETS:
            self.assertIn(f"{name} {address} {port} {host}", files["tests/test.sh"])
        self.assertIn(f"verifier {NONCE}", files["tests/test.sh"])
        self.assertEqual(files["tests/probe.sh"], gates.PROBE_SCRIPT.read_text(encoding="utf-8"))

    def test_spoofed_host_is_probed_and_denied_outside_install(self):
        spoofed = [t for t in gates.T006_TARGETS if t[0] == "spoofed-host"]
        self.assertEqual(len(spoofed), 1)
        self.assertNotEqual(spoofed[0][1], spoofed[0][3])
        self.assertEqual(spoofed[0][3], gates.T006_CONTROL_HOST)
        self.assertEqual([gates.T006_EXPECT[p]["spoofed-host"] for p in gates.T006_PHASES],
                         ["connect", "deny", "deny"])


class ProbeEvaluationTests(unittest.TestCase):
    def evaluate(self, phase, text=None, hits=None):
        return gates.evaluate_phase(phase, probe_lines(phase) if text is None else text, NONCE,
                                    good_hits() if hits is None else hits)

    def test_expected_outcomes_pass_every_phase(self):
        for phase in gates.T006_PHASES:
            self.assertEqual(self.evaluate(phase)["outcome"], "pass", phase)

    def test_classification(self):
        self.assertEqual(gates.classify_probe({"exit": 0, "status": "HTTP/1.0 301 Moved"}), "connected")
        self.assertEqual(gates.classify_probe({"exit": 0, "status": ""}), "denied")  # sidecar closes silently
        self.assertEqual(gates.classify_probe({"exit": 7, "status": ""}), "denied")
        self.assertEqual(gates.classify_probe({"exit": 124, "status": ""}), "denied")
        for line in ({"exit": 0, "status": "SSH-2.0"}, {"exit": "0", "status": ""}, {"status": ""}, None):
            self.assertEqual(gates.classify_probe(line), "inconclusive", line)

    def test_a_leak_or_a_missing_permitted_connection_fails(self):
        connected = {"exit": 0, "status": "HTTP/1.1 200 OK"}
        denied = {"exit": 7, "status": ""}
        cases = [
            ("agent", {"provider-api": connected}),
            ("agent", {"raw-ip": connected}),
            ("agent", {"spoofed-host": connected}),
            ("agent", {"install-source": connected}),
            ("agent", {"host-control": denied}),
            ("verifier", {"host-control": connected}),
            ("verifier", {"provider-api": connected}),
            ("install", {"install-source": denied}),
            ("install", {"provider-api": {"exit": 0, "status": "garbage"}}),
        ]
        for phase, overrides in cases:
            check = self.evaluate(phase, probe_lines(phase, overrides=overrides))
            self.assertEqual(check["outcome"], "fail", (phase, overrides))

    def test_missing_or_malformed_evidence_is_inconclusive_and_fails(self):
        full = probe_lines("agent")
        lines = full.splitlines()
        cases = {
            "empty": "",
            "one probe missing": "\n".join(lines[:-1]),
            "duplicate": full + lines[0],
            "not json": full + "{oops",
            "unknown probe": full + json.dumps({"phase": "agent", "probe": "extra", "nonce": NONCE}),
            "other nonce": probe_lines("agent", nonce="f" * 32),
            "other phase": probe_lines("agent").replace('"phase": "agent"', '"phase": "install"'),
        }
        for name, text in cases.items():
            self.assertEqual(self.evaluate("agent", text)["outcome"], "fail", name)
        self.assertEqual(gates.evaluate_phase("agent", None, NONCE, good_hits())["outcome"], "fail")

    def test_control_endpoint_must_corroborate(self):
        self.assertEqual(self.evaluate("agent", hits=good_hits()[:1])["outcome"], "fail")
        leaked = good_hits() + [f"/t006/verifier/host-control/{NONCE}"]
        self.assertEqual(self.evaluate("verifier", hits=leaked)["outcome"], "fail")
        forwarded = good_hits() + [f"/t006/agent/spoofed-host/{NONCE}"]
        self.assertEqual(self.evaluate("agent", hits=forwarded)["outcome"], "fail")

    def test_real_control_endpoint_records_hits(self):
        with gates.ControlEndpoint(0) as control:
            with urllib.request.urlopen(f"http://127.0.0.1:{control.port}/t006/agent/host-control/x",
                                        timeout=10) as response:
                self.assertEqual(response.status, 204)
        self.assertEqual(control.hits, ["/t006/agent/host-control/x"])


class T006RunTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.evidence = passed_evidence(self.dir, "T003")

    def run_gate(self, **runner_args):
        endpoint = FakeEndpoint()
        runner = HarborRunner(endpoint, **runner_args)
        work = self.dir / "work"
        work.mkdir()
        record = gates.run_t006(runner, gates.PINS, "/h/venv/bin/harbor", work, "c" * 40, NONCE, endpoint,
                                evidence=self.evidence, environ={"PATH": "/usr/bin"})
        return record, runner

    def test_enforced_policy_passes(self):
        record, runner = self.run_gate()
        self.assertEqual(record["status"], "passed", record["checks"])
        self.assertEqual([c["id"] for c in record["checks"]],
                         ["harbor-run", "phase-install", "phase-agent", "phase-verifier"])
        self.assertIs(record["executionAuthorization"], False)
        self.assertEqual(record["configSha256"], gates.canonical_sha256(gates.t006_config()))
        self.assertEqual(record["checks"][0]["imageId"], "sha256:" + "c" * 64)
        self.assertTrue((self.dir / "work/task/task.toml").is_file())

    def test_a_leak_fails_and_closes_t007(self):
        outputs = {p: probe_lines(p) for p in gates.T006_PHASES}
        outputs["agent"] = probe_lines("agent", overrides={"provider-api": {"exit": 0, "status": "HTTP/1.1 404"}})
        record, _ = self.run_gate(outputs=outputs)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["laterGates"], {"T005": "not-run", "T004": "not-run"})
        self.assertIn("infeasible", record["consequence"])

    def test_no_probe_output_after_harbor_ran_fails(self):
        record, _ = self.run_gate(outputs={}, harbor_error="egress control unsupported")
        self.assertEqual(record["status"], "failed")
        self.assertIn("egress control unsupported", record["checks"][0]["reason"])

    def test_duplicate_probe_output_is_inconclusive(self):
        record, _ = self.run_gate()
        self.assertEqual(record["status"], "passed")
        work = self.dir / "work2"
        work.mkdir()
        endpoint = FakeEndpoint()
        runner = HarborRunner(endpoint)
        copy_dir = work / "jobs" / f"t006-{NONCE[:12]}" / "trial-2" / "agent"
        copy_dir.mkdir(parents=True)
        (copy_dir / "probe-agent.jsonl").write_text(probe_lines("agent"))
        record = gates.run_t006(runner, gates.PINS, "/h/venv/bin/harbor", work, "c" * 40, NONCE, endpoint,
                                evidence=self.evidence, environ={})
        self.assertEqual(record["status"], "failed")
        self.assertIn("2 files", [c for c in record["checks"] if c["id"] == "phase-agent"][0]["reason"])

    def test_home_paths_never_reach_the_record(self):
        home = str(Path.home())
        record, _ = self.run_gate(harbor_error=f"{home}/braid-harbor/t003-venv/bin/harbor exited 1: {gates.ROOT}/x")
        text = json.dumps(record)
        self.assertNotIn(home + "/", text)
        self.assertNotIn(str(gates.ROOT), text)

    def test_preconditions_refuse_before_harbor_and_record_nothing(self):
        cases = {
            "wrong image": {"info": inspect_info(Architecture="amd64")},
            "no image": {"info": gates.GateError("No such image")},
            "other harbor": {"version": "0.28.0"},
            "not a harbor venv": {"version": gates.GateError("no such file")},
        }
        for name, runner_args in cases.items():
            with self.subTest(name), self.assertRaises(gates.Refused):
                work = self.dir / name.replace(" ", "-")
                work.mkdir()
                runner = HarborRunner(FakeEndpoint(), **runner_args)
                try:
                    gates.run_t006(runner, gates.PINS, "/h/venv/bin/harbor", work, "c" * 40, NONCE,
                                   FakeEndpoint(), evidence=self.evidence, environ={})
                finally:
                    self.assertFalse(runner.harbor_ran(), name)

    def test_prior_gate_not_passed_or_passed_for_other_pins_refuses(self):
        pins = copy.deepcopy(gates.PINS)
        pins["harbor"]["version"] = "0.26.0"
        for evidence in (passed_evidence(self.dir), passed_evidence(self.dir, "T003", pins=pins)):
            runner = HarborRunner(FakeEndpoint())
            with self.assertRaises(gates.Refused):
                gates.run_t006(runner, gates.PINS, "/h/venv/bin/harbor", self.dir, "c" * 40, NONCE,
                               FakeEndpoint(), evidence=evidence, environ={})
            self.assertEqual(runner.calls, [])


class CostGateTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.evidence = passed_evidence(self.dir, "T003", "T006")

    def test_subscription_routes_pass_and_paid_routes_refuse(self):
        for route in gates.T005_ROUTE_CANDIDATES:
            self.assertEqual(gates.route_problems(route), [])
        ok = {"route": "host-proxy", "agentEnv": {"ANTHROPIC_API_KEY": ""}, "harborArgs": []}
        self.assertEqual(gates.route_problems(ok), [])
        refused = [
            {"route": "api-key", "agentEnv": {}, "harborArgs": []},
            {"route": "bedrock", "agentEnv": {}, "harborArgs": []},
            {"route": "host-proxy", "agentEnv": {"ANTHROPIC_API_KEY": "sk-ant-x"}, "harborArgs": []},
            {"route": "host-proxy", "agentEnv": {"CLAUDE_CODE_USE_BEDROCK": "1"}, "harborArgs": []},
            {"route": "readonly-mount", "agentEnv": {}, "harborArgs": ["--api-key-name", "K"]},
            {"route": "readonly-mount", "agentEnv": [], "harborArgs": []},
            {"route": "readonly-mount", "agentEnv": {}, "harborArgs": "--base-url=x"},
            "host-proxy",
        ]
        for route in refused:
            self.assertNotEqual(gates.route_problems(route), [], route)

    def test_one_trial_is_one_unit_bound_to_the_account(self):
        r = readings()
        admitted = gates.trial_admit(r["pre"], NOW, r["cohort"], r["credentialAccount"])
        self.assertEqual((admitted["proceed"], admitted["reason"]), (True, "within-caps"))
        self.assertEqual(admitted["accountSha256"], gates.account_sha256("owner-plan-1"))
        self.assertNotIn("owner-plan-1", json.dumps(admitted))
        cases = {
            "other-account": dict(r["pre"], account="someone-else"),
            "unnamed-account": dict(r["pre"], account=" "),
            "unparseable-reading-envelope": r["pre"]["reading"],
            "missing-pre-reading": None,
        }
        for reason, envelope in cases.items():
            decision = gates.trial_admit(envelope, NOW, r["cohort"], r["credentialAccount"])
            self.assertEqual((decision["proceed"], decision["reason"]), (False, reason))
        unnamed = gates.trial_admit(r["pre"], NOW, r["cohort"], "")
        self.assertEqual(unnamed["reason"], "credential-account-unnamed")

    def test_an_email_looking_label_refuses(self):
        email = readings(account="owner@example.com")
        decision = gates.trial_admit(email["pre"], NOW, email["cohort"], email["credentialAccount"])
        self.assertEqual((decision["proceed"], decision["reason"]), (False, "account-label-not-opaque"))
        r = readings()
        mixed = gates.trial_admit(dict(r["pre"], account="plan-1@x"), NOW, r["cohort"], r["credentialAccount"])
        self.assertEqual(mixed["reason"], "account-label-not-opaque")
        settle = gates.trial_settle(r["pre"], dict(r["post"], account="a@b"), NOW, r["cohort"], r["credentialAccount"])
        self.assertEqual(settle["reason"], "account-label-not-opaque")
        only_credential = gates.trial_admit(r["pre"], NOW, r["cohort"], "a@b")
        self.assertEqual(only_credential["reason"], "account-label-not-opaque")
        self.assertEqual(gates.trial_admit(None, NOW, r["cohort"], "a@b")["reason"], "account-label-not-opaque")
        evidence = passed_evidence(self.dir, "T003", "T006")
        post_email = readings()
        post_email["post"] = dict(post_email["post"], account="a@b")
        no_pre = dict(readings(), credentialAccount="a@b", pre=None)
        for case in (email, post_email, no_pre):
            with self.assertRaisesRegex(gates.Refused, "account-label-not-opaque"):
                gates.run_t005(case, NOW, "c" * 40, evidence=evidence)

    def test_a_stop_never_launches(self):
        launched = []
        r = readings()
        stop = gates.gated_trial(None, NOW, r["cohort"], r["credentialAccount"], lambda: launched.append(1))
        self.assertEqual((stop["launched"], launched), (False, []))
        go = gates.gated_trial(r["pre"], NOW, r["cohort"], r["credentialAccount"], lambda: launched.append(1))
        self.assertEqual((go["launched"], launched), (True, [1]))

    def test_every_procedure_005_control_stops(self):
        r = readings()
        check = gates.run_t005_controls(r["pre"], r["post"], NOW, r["cohort"], r["credentialAccount"])
        self.assertEqual(check["outcome"], "pass", check)
        self.assertEqual(len(check["controls"]), 11)
        self.assertFalse(any(c["trialStarted"] for c in check["controls"]))

    def test_controls_detect_a_gate_that_ignores_the_account(self):
        r = readings()
        original = gates._account_stop
        ignoring = lambda envelope, account, role: (  # noqa: E731
            None if isinstance(envelope, dict) else original(envelope, account, role))
        with mock.patch.object(gates, "_account_stop", ignoring):
            check = gates.run_t005_controls(r["pre"], r["post"], NOW, r["cohort"], r["credentialAccount"])
        self.assertEqual(check["outcome"], "fail")

    def test_run_records_hashes_not_the_account(self):
        record = gates.run_t005(readings(), NOW, "c" * 40, evidence=self.evidence)
        self.assertEqual(record["status"], "passed", record["checks"])
        self.assertNotIn("owner-plan-1", json.dumps(record))
        self.assertIs(record["live"]["admit"]["executionAuthorization"], False)

    def test_a_failed_control_closes_t007(self):
        with mock.patch.object(gates, "t005_controls", lambda *a: [("never", "admit", a[:1] + a[2:4], "x")]):
            record = gates.run_t005(readings(), NOW, "c" * 40, evidence=self.evidence)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["laterGates"], {"T004": "not-run"})

    def test_live_stops_are_not_gate_failures(self):
        for case in (readings(weeklyPercent=85), readings(post={"weeklyPercent": 99})):
            with self.assertRaises(gates.QuotaStop):
                gates.run_t005(case, NOW, "c" * 40, evidence=self.evidence)

    def test_binding_and_precondition_errors_refuse(self):
        bad = readings()
        bad["post"]["account"] = "someone-else"
        cases = [(bad, self.evidence), (dict(readings(), extra=1), self.evidence),
                 (readings(), passed_evidence(self.dir, "T003"))]
        for case, evidence in cases:
            with self.assertRaises(gates.Refused):
                gates.run_t005(case, NOW, "c" * 40, evidence=evidence)

    def test_readings_shape(self):
        self.assertEqual(gates.readings_problems(readings()), [])
        for bad in ({}, [], dict(readings(), extra=1)):
            self.assertNotEqual(gates.readings_problems(bad), [], bad)


class CredentialScanTests(unittest.TestCase):
    SAMPLES = {
        "anthropic-key": [b"key sk-ant-api03-" + b"A" * 40, b"sk-ant-admin01-" + b"B" * 30],
        "credential-variable": [b"CLAUDE_CODE_OAUTH_TOKEN=abcdefgh12345678",
                                b"CLAUDE_CODE_OAUTH_REFRESH_TOKEN: 'abcdefgh12345678'"],
        "oauth-json": [b'{"refreshToken": "abcdefgh12345678"}', b'{\\"accessToken\\":\\"abcdefgh12345678\\"}'],
        "bearer": [b"Authorization: Bearer abcdefghijklmnop1234",
                   b'"Authorization": "Bearer abcdefghijklmnop1234"'],
        "api-key-header": [b"x-api-key: abcdefghijklmnop1234"],
        "t004-canary": [b"BRAID-T004-CANARY-" + b"a" * 32],
    }

    def clean(self, route):
        return {s: {"scanned": True, "bytes": 10, "findings": []} for s in gates.required_surfaces(route)}

    def test_each_pattern_is_found_without_its_value(self):
        for name, samples in self.SAMPLES.items():
            for data in samples:
                findings = gates.credential_findings(b"prefix " + data)
                self.assertIn(name, [f["pattern"] for f in findings], data)
                self.assertNotIn(data.decode(), json.dumps(findings))
        clean = (b"sk-ant-", b"ANTHROPIC_API_KEY=", b"ANTHROPIC_API_KEY=\nPATH_AND_MORE_TEXT",
                 b'{"accessToken": ""}', b"no secrets here")
        for text in clean:
            self.assertEqual(gates.credential_findings(text), [], text)

    def test_surfaces_per_route(self):
        self.assertEqual(set(gates.required_surfaces("host-proxy")) - set(gates.required_surfaces("readonly-mount")),
                         {"proxy-logs", "proxy-state"})
        with self.assertRaises(ValueError):
            gates.required_surfaces("api-key")

    def test_clean_scan_passes_and_every_gap_fails(self):
        for route in gates.T005_ROUTES:
            self.assertEqual(gates.scan_problems(route, self.clean(route)), [])
            for surface in gates.required_surfaces(route):
                for gap in ("missing", "unscanned", "no findings list", "findings None", "no bytes"):
                    scans = self.clean(route)
                    if gap == "missing":
                        scans.pop(surface)
                    elif gap == "unscanned":
                        scans[surface]["scanned"] = False
                    elif gap == "no findings list":
                        scans[surface].pop("findings")
                    elif gap == "findings None":
                        scans[surface]["findings"] = None
                    else:
                        scans[surface]["bytes"] = 0
                    self.assertNotEqual(gates.scan_problems(route, scans), [], (surface, gap))
        extra = dict(self.clean("readonly-mount"), **{"proxy-logs": {"scanned": True, "bytes": 1, "findings": []}})
        self.assertNotEqual(gates.scan_problems("readonly-mount", extra), [])
        self.assertNotEqual(gates.scan_problems("api-key", {}), [])
        self.assertNotEqual(gates.scan_problems("host-proxy", []), [])

    def test_a_planted_token_in_any_surface_fails_the_gate(self):
        for surface in gates.required_surfaces("host-proxy"):
            for name, samples in self.SAMPLES.items():
                scans = self.clean("host-proxy")
                scans[surface]["findings"] = gates.credential_findings(samples[0])
                problems = gates.scan_problems("host-proxy", scans)
                self.assertTrue(any(surface in p for p in problems), (surface, name))

    def test_canary_control(self):
        self.assertEqual(gates.scanner_self_test(), [])
        self.assertNotEqual(gates.canary_problems(self.clean("host-proxy"), ["proxy-logs"]), [])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.dir / "record.json"

    def main(self, *argv, runner=None, evidence=None, now=NOW):
        out, err = io.StringIO(), io.StringIO()

        def forbidden(argv, timeout):
            raise AssertionError(f"ran {argv}")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gates.main(list(argv), runner=runner or forbidden, commit="d" * 40, now=now,
                              gate_evidence=evidence or passed_evidence(self.dir))
        return code, out.getvalue(), err.getvalue()

    def test_committed_plans_are_frozen(self):
        for gate in LATER:
            committed = json.loads(gates.GATE_EVIDENCE[gate].read_text(encoding="utf-8"))
            self.assertEqual(committed["status"], "planned", gate)
            plan = gates.gate_plan(gate, gates.PINS, committed["candidateCommit"])
            if gate == "T005":
                # The plan names the quota module from before step 6 of SPEC-065, so it needs a new plan before a run.
                # Every other field is the one of today, and the hash of the config follows from the replaced one.
                path = "agent_braid/harness_quota.py"
                step6 = json.loads((spec065_records.POST_WITHDRAWAL / "step6-20261230.json").read_text(encoding="utf-8"))
                self.assertEqual(plan["config"]["quotaModuleSha256"], spec065_records.current_hashes()[path])
                plan["config"]["quotaModuleSha256"] = step6["files"][path]["sha256Before"]
                plan["configSha256"] = gates.canonical_sha256(plan["config"])
            self.assertEqual(committed, plan, gate)

    def test_plans_name_command_preconditions_and_writes(self):
        for gate in LATER:
            plan = gates.gate_plan(gate, gates.PINS, "d" * 40)
            run_plan = plan["runPlan"]
            self.assertIn(f"--gate {gate} --run", run_plan["command"], gate)
            self.assertTrue(run_plan["preconditions"] and run_plan["writes"] and run_plan["terminal"], gate)
            self.assertEqual(run_plan["maxRuns"], 1)
            self.assertIs(plan["executionAuthorization"], False)
            self.assertEqual(gates._flatten(plan["offlineProblems"]), [], gate)
            text = json.dumps(plan)
            self.assertNotIn("/Users/", text)
            self.assertNotIn("/home/", text)
        self.assertEqual(gates.gate_plan("T004", gates.PINS, "d" * 40)["runPlan"]["blockedOn"],
                         list(gates.T004_BLOCKERS))

    def test_gate_order_is_oq1(self):
        self.assertEqual(gates.GATE_ORDER, ("T003", "T006", "T005", "T004"))
        evidence = passed_evidence(self.dir, "T003")
        hashes = gates.current_input_hashes(gates.PINS)
        self.assertEqual(gates.prior_gate_problems("T006", evidence, hashes), [])
        self.assertNotEqual(gates.prior_gate_problems("T005", evidence, hashes), [])
        evidence["T003"].write_text(json.dumps({"status": "passed", "pinsSha256": "0" * 64}))
        self.assertNotEqual(gates.prior_gate_problems("T006", evidence, hashes), [])
        evidence["T003"].write_text("garbage")
        self.assertNotEqual(gates.prior_gate_problems("T006", evidence), [])

    def test_committed_t003_record_satisfies_t006(self):
        self.assertEqual(gates.prior_gate_problems("T006", None, gates.current_input_hashes(gates.PINS)), [])

    def test_dry_runs_write_plans_and_run_nothing(self):
        for gate in LATER:
            target = self.dir / f"{gate}-plan.json"
            code, out, _ = self.main("--gate", gate, "--evidence", str(target))
            self.assertEqual(code, 0, gate)
            self.assertEqual(json.loads(target.read_text())["status"], "planned")
            self.assertIn("--run", out)

    def assert_refused(self, *argv, **kwargs):
        code, _, err = self.main(*argv, "--evidence", str(self.target), **kwargs)
        self.assertEqual(code, 2, (argv, err))
        self.assertIn("REFUSED", err)
        self.assertFalse(self.target.exists(), argv)

    def test_runs_refuse_without_recording_when_preconditions_fail(self):
        work = self.dir / "work"
        self.assert_refused("--gate", "T004", "--run", "--route", "host-proxy")
        self.assert_refused("--gate", "T004", "--run", "--readings", "x",
                            evidence=passed_evidence(self.dir, "T003", "T006", "T005"))
        self.assert_refused("--gate", "T006", "--run", "--harbor", "/h", "--work", str(work))
        self.assert_refused("--gate", "T005", "--run", "--readings", str(self.dir / "missing.json"))
        self.assertFalse(work.exists())

    def test_t005_refuses_a_malformed_readings_file(self):
        evidence = passed_evidence(self.dir, "T003", "T006")
        file = self.dir / "readings.json"
        for content in (dict(readings(), extra=1), readings(account="")):
            file.write_text(json.dumps(content))
            self.assert_refused("--gate", "T005", "--run", "--readings", str(file), evidence=evidence)

    def test_t006_run_refuses_missing_image_busy_port_existing_or_inner_work(self):
        evidence = passed_evidence(self.dir, "T003")
        (self.dir / "exists").mkdir()
        no_image = HarborRunner(FakeEndpoint(), info=gates.GateError("No such image"))
        for work in (self.dir / "fresh", self.dir / "exists", ROOT / "t006-work"):
            self.assert_refused("--gate", "T006", "--run", "--harbor", "/h/bin/harbor", "--work", str(work),
                                runner=no_image, evidence=evidence)
        self.assertFalse(no_image.harbor_ran())

        def busy(*args):
            raise OSError("Address already in use")
        runner = HarborRunner(FakeEndpoint())
        with mock.patch.object(gates, "ControlEndpoint", busy):
            self.assert_refused("--gate", "T006", "--run", "--harbor", "/h/bin/harbor", "--work",
                                str(self.dir / "fresh"), runner=runner, evidence=evidence)
        self.assertFalse(runner.harbor_ran())
        self.assertFalse((self.dir / "fresh").exists())

    def test_t006_run_writes_its_record(self):
        evidence = passed_evidence(self.dir, "T003")
        endpoint = FakeEndpoint()
        runner = HarborRunner(endpoint)
        with mock.patch.object(gates, "ControlEndpoint", lambda: endpoint), \
                mock.patch.object(gates.secrets, "token_hex", lambda n: NONCE):
            code, _, _ = self.main("--gate", "T006", "--run", "--harbor", "/h/bin/harbor", "--work",
                                   str(self.dir / "w"), "--evidence", str(self.target), runner=runner,
                                   evidence=evidence)
        record = json.loads(self.target.read_text())
        self.assertEqual((code, record["status"]), (0, "passed"))
        harbor_call = [c for c in runner.calls if c[0] == "env"][0]
        self.assertEqual(harbor_call[1], "-i")

    def test_t005_run_writes_a_record_or_stops_on_quota(self):
        evidence = passed_evidence(self.dir, "T003", "T006")
        file = self.dir / "readings.json"
        file.write_text(json.dumps(readings(weeklyPercent=85)))
        code, _, err = self.main("--gate", "T005", "--run", "--readings", str(file), "--evidence", str(self.target),
                                 evidence=evidence)
        self.assertEqual(code, 3)
        self.assertIn("QUOTA STOP", err)
        self.assertFalse(self.target.exists())
        file.write_text(json.dumps(readings()))
        code, _, _ = self.main("--gate", "T005", "--run", "--readings", str(file), "--evidence", str(self.target),
                               evidence=evidence)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.target.read_text())["status"], "passed")

    def test_final_records_are_not_overwritten(self):
        self.target.write_text(json.dumps({"status": "passed"}))
        code, _, _ = self.main("--gate", "T006", "--evidence", str(self.target))
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(self.target.read_text()), {"status": "passed"})


if __name__ == "__main__":
    unittest.main()
