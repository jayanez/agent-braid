# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T006, T005 and T004 (procedure_006, procedure_005, procedure_004) and the trial image.

Every test is offline: fake command runners and a fake control endpoint stand in for Docker
and Harbor. Nothing here builds an image, runs a container, authenticates, calls a model or
reads quota. Each pure check is shown to refuse its mutation controls, and each committed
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import har_harbor_gates as gates  # noqa: E402

DOCKERFILE = (gates.IMAGE_DIR / "Dockerfile").read_text(encoding="utf-8")
NONCE = "0123456789abcdef0123456789abcdef"
NOW = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def reading(moment: datetime, five_hour=5, weekly=20, extra=False) -> dict:
    return {"source": "operator-typed-usage", "observedAt": stamp(moment), "fiveHourPercent": five_hour,
            "weeklyPercent": weekly, "extraUsageEnabled": extra}


def readings(account="owner-plan-1", **pre_changes) -> dict:
    pre = reading(NOW - timedelta(minutes=2))
    pre.update(pre_changes)
    return {"credentialAccount": account, "cohort": {"unitsUsed": 0, "cohortWeeklyPercent": 0},
            "pre": {"account": account, "reading": pre},
            "post": {"account": account, "reading": reading(NOW - timedelta(minutes=1))}}


def inspect_info(**changes) -> dict:
    labels = dict(gates.expected_image_labels(gates.PINS), **{"org.opencontainers.image.version": "24.04"})
    info = {"Id": "sha256:" + "c" * 64, "Os": "linux", "Architecture": "arm64",
            "Config": {"Labels": labels, "Env": ["PATH=/usr/local/bin:/usr/bin"]}}
    info.update(changes)
    return info


def probe_lines(phase: str, nonce: str = NONCE, overrides=None) -> str:
    lines = []
    for name, host, port in gates.T006_TARGETS:
        connect = gates.T006_EXPECT[phase][name] == "connect"
        line = {"phase": phase, "probe": name, "host": host, "port": port, "nonce": nonce,
                "exit": 0 if connect else 7, "status": "HTTP/1.1 204 No Content" if connect else ""}
        line.update((overrides or {}).get(name, {}))
        lines.append(json.dumps(line))
    return "\n".join(lines) + "\n"


def good_hits(nonce: str = NONCE) -> list:
    return [f"/t006/{phase}/host-control/{nonce}" for phase in ("install", "agent")]


def passed_evidence(directory: Path, *gate_ids) -> dict:
    paths = {}
    for gate in gates.GATE_ORDER:
        paths[gate] = directory / f"{gate}.json"
        status = "passed" if gate in gate_ids else "planned"
        paths[gate].write_text(json.dumps({"status": status}))
    return paths


class FakeEndpoint:
    def __init__(self):
        self.hits = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class HarborRunner:
    """Answers `docker image inspect` and fakes one Harbor job that writes probe output."""

    def __init__(self, endpoint, info=None, outputs=None, hits=None, harbor_error=None):
        self.endpoint, self.calls = endpoint, []
        self.info = inspect_info() if info is None else info
        self.outputs = {p: probe_lines(p) for p in gates.T006_PHASES} if outputs is None else outputs
        self.hits = good_hits() if hits is None else hits
        self.harbor_error = harbor_error

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        if argv[:3] == ["docker", "image", "inspect"]:
            return json.dumps(self.info)
        if argv[0] == "env":
            jobs = Path(argv[argv.index("--jobs-dir") + 1]) / argv[argv.index("--job-name") + 1] / "trial-1"
            for phase, text in self.outputs.items():
                folder = jobs / ("verifier" if phase == "verifier" else "agent")
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"probe-{phase}.jsonl").write_text(text)
            self.endpoint.hits.extend(self.hits)
            if self.harbor_error:
                raise gates.GateError(self.harbor_error)
            return ""
        raise AssertionError(f"unexpected command {argv}")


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
        }
        for name, text in mutations.items():
            self.assertNotEqual(gates.image_recipe_problems(text, gates.PINS), [], name)

    def test_built_image_check(self):
        self.assertEqual(gates.image_inspect_problems(inspect_info(), gates.PINS), [])
        bad = {
            "x86": inspect_info(Architecture="amd64"),
            "no id": inspect_info(Id="latest"),
            "label": inspect_info(Config={"Labels": {}, "Env": []}),
            "token env": inspect_info(Config={"Labels": gates.expected_image_labels(gates.PINS),
                                              "Env": ["CLAUDE_CODE_OAUTH_TOKEN=x"]}),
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
        argv = gates.harbor_argv("/h", Path("/w/task"), Path("/w/jobs"), "t006-x", Path("/w/c.json"))
        self.assertEqual(gates.harbor_argv_problems(argv), [])
        for flag in gates.HARBOR_FORBIDDEN_FLAGS:
            self.assertNotEqual(gates.harbor_argv_problems(argv + [flag, "x"]), [], flag)
        self.assertNotEqual(gates.harbor_argv_problems(argv + ["--allow-agent-host=api.anthropic.com"]), [])
        swapped = [("--n-attempts", "2"), ("--env", "modal"), ("--agent-import-path", "x:Y"), ("--n-concurrent", "4")]
        for flag, value in swapped:
            changed = list(argv)
            changed[changed.index(flag) + 1] = value
            self.assertNotEqual(gates.harbor_argv_problems(changed), [], flag)
        self.assertNotEqual(gates.harbor_argv_problems(["env", "ANTHROPIC_API_KEY=x"] + argv[1:]), [])
        self.assertNotEqual(gates.harbor_argv_problems(argv + ["--n-attempts", "1"]), [])
        self.assertNotEqual(gates.harbor_argv_problems(["harbor", "jobs"]), [])

    def test_task_files_carry_the_nonce_and_every_target(self):
        files = gates.t006_task_files(NONCE)
        self.assertEqual(sorted(files), ["instruction.md", "task.toml", "tests/probe.sh", "tests/test.sh"])
        for name, host, port in gates.T006_TARGETS:
            self.assertIn(f"{name} {host} {port}", files["tests/test.sh"])
        self.assertIn(f"verifier {NONCE}", files["tests/test.sh"])
        self.assertEqual(files["tests/probe.sh"], gates.PROBE_SCRIPT.read_text(encoding="utf-8"))


class ProbeEvaluationTests(unittest.TestCase):
    def evaluate(self, phase, text=None, hits=None):
        return gates.evaluate_phase(phase, probe_lines(phase) if text is None else text, NONCE,
                                    good_hits() if hits is None else hits)

    def test_expected_outcomes_pass_every_phase(self):
        for phase in gates.T006_PHASES:
            self.assertEqual(self.evaluate(phase)["outcome"], "pass", phase)

    def test_classification(self):
        self.assertEqual(gates.classify_probe({"exit": 0, "status": "HTTP/1.0 301 Moved"}), "connected")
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


class T006RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.evidence = passed_evidence(self.dir, "T003")

    def tearDown(self):
        self.tmp.cleanup()

    def run_gate(self, **runner_args):
        endpoint = FakeEndpoint()
        runner = HarborRunner(endpoint, **runner_args)
        work = self.dir / "work"
        work.mkdir()
        record = gates.run_t006(runner, gates.PINS, "/h/harbor", work, "c" * 40, NONCE,
                                endpoint=lambda: endpoint, evidence=self.evidence)
        return record, runner

    def test_enforced_policy_passes(self):
        record, runner = self.run_gate()
        self.assertEqual(record["status"], "passed", record["checks"])
        self.assertEqual([c["id"] for c in record["checks"]],
                         ["prior-gates", "offline", "image", "harbor-run", "phase-install", "phase-agent",
                          "phase-verifier"])
        self.assertIs(record["executionAuthorization"], False)
        self.assertEqual(record["configSha256"], gates.canonical_sha256(gates.t006_config()))
        self.assertTrue((self.dir / "work/task/task.toml").is_file())

    def test_a_leak_fails_and_closes_t007(self):
        outputs = {p: probe_lines(p) for p in gates.T006_PHASES}
        outputs["agent"] = probe_lines("agent", overrides={"provider-api": {"exit": 0, "status": "HTTP/1.1 404"}})
        record, _ = self.run_gate(outputs=outputs)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["laterGates"], {"T005": "not-run", "T004": "not-run"})

    def test_no_probe_output_fails_even_when_harbor_errors(self):
        record, _ = self.run_gate(outputs={}, harbor_error="egress control unsupported")
        self.assertEqual(record["status"], "failed")
        self.assertIn("egress control unsupported", record["checks"][3]["reason"])

    def test_wrong_image_stops_before_harbor(self):
        record, runner = self.run_gate(info=inspect_info(Architecture="amd64"))
        self.assertEqual(record["status"], "failed")
        self.assertFalse(any(call[0] == "env" for call in runner.calls))
        self.assertTrue(all(c["outcome"] == "not-run" for c in record["checks"][3:]))

    def test_prior_gate_not_passed_stops_before_docker(self):
        self.evidence = passed_evidence(self.dir)
        record, runner = self.run_gate()
        self.assertEqual(record["status"], "failed")
        self.assertEqual(runner.calls, [])


class CostGateTests(unittest.TestCase):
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
        try:
            gates._account_stop = lambda envelope, account, role: (
                None if isinstance(envelope, dict) else original(envelope, account, role))
            check = gates.run_t005_controls(r["pre"], r["post"], NOW, r["cohort"], r["credentialAccount"])
        finally:
            gates._account_stop = original
        self.assertEqual(check["outcome"], "fail")

    def test_run_records_hashes_not_the_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = passed_evidence(Path(tmp), "T003", "T006")
            record = gates.run_t005(readings(), NOW, "c" * 40, evidence)
        self.assertEqual(record["status"], "passed", record["checks"])
        self.assertNotIn("owner-plan-1", json.dumps(record))
        self.assertIs(record["live"]["admit"]["executionAuthorization"], False)

    def test_a_live_stop_is_not_a_gate_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = passed_evidence(Path(tmp), "T003", "T006")
            with self.assertRaises(gates.QuotaStop):
                gates.run_t005(readings(weeklyPercent=85), NOW, "c" * 40, evidence)

    def test_readings_shape(self):
        self.assertEqual(gates.readings_problems(readings()), [])
        for bad in ({}, [], dict(readings(), extra=1)):
            self.assertNotEqual(gates.readings_problems(bad), [], bad)


class CredentialScanTests(unittest.TestCase):
    SAMPLES = {
        "anthropic-key": b"key sk-ant-api03-" + b"A" * 40,
        "credential-variable": b"CLAUDE_CODE_OAUTH_TOKEN=abcdefgh12345678",
        "oauth-json": b'{"refreshToken": "abcdefgh12345678"}',
        "bearer": b"Authorization: Bearer abcdefghijklmnop1234",
        "t004-canary": b"BRAID-T004-CANARY-" + b"a" * 32,
    }

    def clean(self, route):
        return {s: {"scanned": True, "findings": []} for s in gates.required_surfaces(route)}

    def test_each_pattern_is_found_without_its_value(self):
        for name, data in self.SAMPLES.items():
            findings = gates.credential_findings(b"prefix " + data)
            self.assertIn(name, [f["pattern"] for f in findings], name)
            self.assertNotIn(data.decode(), json.dumps(findings))
        for clean in (b"sk-ant-", b"ANTHROPIC_API_KEY=", b'{"accessToken": ""}', b"no secrets here"):
            self.assertEqual(gates.credential_findings(clean), [], clean)

    def test_surfaces_per_route(self):
        self.assertEqual(set(gates.required_surfaces("host-proxy")) - set(gates.required_surfaces("readonly-mount")),
                         {"proxy-logs", "proxy-state"})
        with self.assertRaises(ValueError):
            gates.required_surfaces("api-key")

    def test_clean_scan_passes_and_every_gap_fails(self):
        for route in gates.T005_ROUTES:
            self.assertEqual(gates.scan_problems(route, self.clean(route)), [])
            for surface in gates.required_surfaces(route):
                missing = self.clean(route)
                missing.pop(surface)
                self.assertNotEqual(gates.scan_problems(route, missing), [], surface)
                unscanned = self.clean(route)
                unscanned[surface]["scanned"] = False
                self.assertNotEqual(gates.scan_problems(route, unscanned), [], surface)
        extra = dict(self.clean("readonly-mount"), **{"proxy-logs": {"scanned": True, "findings": []}})
        self.assertNotEqual(gates.scan_problems("readonly-mount", extra), [])
        self.assertNotEqual(gates.scan_problems("api-key", {}), [])
        self.assertNotEqual(gates.scan_problems("host-proxy", []), [])

    def test_a_planted_token_in_any_surface_fails_the_gate(self):
        for surface in gates.required_surfaces("host-proxy"):
            for name, data in self.SAMPLES.items():
                scans = self.clean("host-proxy")
                scans[surface]["findings"] = gates.credential_findings(data)
                problems = gates.scan_problems("host-proxy", scans)
                self.assertTrue(any(surface in p for p in problems), (surface, name))

    def test_canary_control(self):
        self.assertEqual(gates.scanner_self_test(), [])
        scans = self.clean("host-proxy")
        self.assertNotEqual(gates.canary_problems(scans, ["proxy-logs"]), [])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def main(self, *argv, runner=None, evidence=None, now=NOW):
        out, err = io.StringIO(), io.StringIO()

        def forbidden(argv, timeout):
            raise AssertionError(f"ran {argv}")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gates.main(list(argv), runner=runner or forbidden, commit="d" * 40, now=now,
                              gate_evidence=evidence or passed_evidence(self.dir))
        return code, out.getvalue(), err.getvalue()

    def test_committed_plans_are_frozen(self):
        for gate in ("T006", "T005", "T004"):
            committed = json.loads(gates.GATE_EVIDENCE[gate].read_text(encoding="utf-8"))
            self.assertEqual(committed["status"], "planned", gate)
            self.assertEqual(committed, gates.gate_plan(gate, gates.PINS, committed["candidateCommit"]), gate)

    def test_plans_name_command_preconditions_and_writes(self):
        for gate in ("T006", "T005", "T004"):
            plan = gates.gate_plan(gate, gates.PINS, "d" * 40)
            run_plan = plan["runPlan"]
            self.assertIn(f"--gate {gate} --run", run_plan["command"], gate)
            self.assertTrue(run_plan["preconditions"] and run_plan["writes"] and run_plan["terminal"], gate)
            self.assertEqual(run_plan["maxRuns"], 1)
            self.assertIs(plan["executionAuthorization"], False)
            self.assertEqual([p for found in plan["offlineProblems"].values() for p in found], [], gate)
            text = json.dumps(plan)
            self.assertNotIn("/Users/", text)
            self.assertNotIn("/home/", text)
        self.assertEqual(gates.gate_plan("T004", gates.PINS, "d" * 40)["runPlan"]["blockedOn"],
                         list(gates.T004_BLOCKERS))

    def test_gate_order_is_oq1(self):
        self.assertEqual(gates.GATE_ORDER, ("T003", "T006", "T005", "T004"))
        evidence = passed_evidence(self.dir, "T003")
        self.assertEqual(gates.prior_gate_problems("T006", evidence), [])
        self.assertNotEqual(gates.prior_gate_problems("T005", evidence), [])
        evidence["T003"].write_text("garbage")
        self.assertNotEqual(gates.prior_gate_problems("T006", evidence), [])

    def test_dry_runs_write_plans_and_run_nothing(self):
        for gate in ("T006", "T005", "T004"):
            target = self.dir / f"{gate}-plan.json"
            code, out, _ = self.main("--gate", gate, "--evidence", str(target))
            self.assertEqual(code, 0, gate)
            self.assertEqual(json.loads(target.read_text())["status"], "planned")
            self.assertIn("--run", out)

    def test_runs_refuse_without_recording_when_preconditions_fail(self):
        target = self.dir / "record.json"
        work = self.dir / "work"
        refusals = [
            ("--gate", "T004", "--run", "--route", "host-proxy"),
            ("--gate", "T006", "--run", "--harbor", "/h", "--work", str(work)),
            ("--gate", "T005", "--run", "--readings", str(self.dir / "missing.json")),
        ]
        for argv in refusals:
            code, _, err = self.main(*argv, "--evidence", str(target))
            self.assertEqual(code, 2, argv)
            self.assertIn("REFUSED", err)
            self.assertFalse(target.exists(), argv)
        self.assertFalse(work.exists())

    def test_t006_run_refuses_missing_image_existing_or_inner_work(self):
        evidence = passed_evidence(self.dir, "T003")
        target = self.dir / "record.json"

        def no_image(argv, timeout):
            raise gates.GateError("No such image")
        (self.dir / "exists").mkdir()
        cases = [(self.dir / "fresh", no_image), (self.dir / "exists", no_image), (ROOT / "t006-work", no_image)]
        for work, runner in cases:
            code, _, err = self.main("--gate", "T006", "--run", "--harbor", "/h", "--work", str(work),
                                     "--evidence", str(target), runner=runner, evidence=evidence)
            self.assertEqual(code, 2, work)
            self.assertFalse(target.exists())
        self.assertFalse((self.dir / "fresh").exists())

    def test_t006_run_writes_its_record(self):
        evidence = passed_evidence(self.dir, "T003")
        target = self.dir / "record.json"
        endpoint = FakeEndpoint()
        runner = HarborRunner(endpoint)
        with mock.patch.object(gates, "ControlEndpoint", lambda: endpoint), \
                mock.patch.object(gates.secrets, "token_hex", lambda n: NONCE):
            code, _, _ = self.main("--gate", "T006", "--run", "--harbor", "/h", "--work", str(self.dir / "w"),
                                   "--evidence", str(target), runner=runner, evidence=evidence)
        record = json.loads(target.read_text())
        self.assertEqual((code, record["status"]), (0, "passed"))
        self.assertNotIn(str(Path.home()), json.dumps(record))

    def test_t005_run_writes_a_record_or_stops_on_quota(self):
        evidence = passed_evidence(self.dir, "T003", "T006")
        target = self.dir / "record.json"
        file = self.dir / "readings.json"
        file.write_text(json.dumps(readings(weeklyPercent=85)))
        code, _, err = self.main("--gate", "T005", "--run", "--readings", str(file), "--evidence", str(target),
                                 evidence=evidence)
        self.assertEqual(code, 3)
        self.assertIn("QUOTA STOP", err)
        self.assertFalse(target.exists())
        file.write_text(json.dumps(readings()))
        code, _, _ = self.main("--gate", "T005", "--run", "--readings", str(file), "--evidence", str(target),
                               evidence=evidence)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(target.read_text())["status"], "passed")

    def test_final_records_are_not_overwritten(self):
        target = self.dir / "record.json"
        target.write_text(json.dumps({"status": "passed"}))
        code, _, _ = self.main("--gate", "T006", "--evidence", str(target))
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(target.read_text()), {"status": "passed"})


if __name__ == "__main__":
    unittest.main()
