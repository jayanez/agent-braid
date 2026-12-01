# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T003 (REQ-003 / SC-003, procedure_003): the runtime and pinning gate.

Every test uses a fake command runner: nothing here installs Harbor, pulls an image,
contacts a registry or runs a container. The negative controls of procedure_003 (a
`latest` tag, a tag without a digest, a missing or mismatched runtime, Harbor, adapter
or image pin) must all refuse with a recorded reason.
"""
from __future__ import annotations

import contextlib
import copy
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import har_harbor_gates as gates  # noqa: E402

WHEEL = b"fake harbor wheel bytes"
WHEEL_SHA = sha256(WHEEL).hexdigest()
DIGEST = "sha256:" + "a" * 64
IMAGE = "docker.io/library/python@" + DIGEST


def complete_pins():
    pins = copy.deepcopy(gates.PINS)
    pins["harbor"]["sha256"] = WHEEL_SHA
    for adapter in pins["adapters"]:
        adapter["version"] = "1.2.3"
        adapter["artifactDigest"] = "sha256:" + "b" * 64
    pins["images"] = [IMAGE]
    return pins


class FakeRunner:
    """Answers the gate's commands from a table; records every call."""

    def __init__(self, pins, **overrides):
        self.pins = pins
        self.calls = []
        self.overrides = overrides

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        key = self.key(argv)
        if key in self.overrides:
            answer = self.overrides[key]
            if isinstance(answer, Exception):
                raise answer
            return answer
        runtime = self.pins["runtime"]
        if key == "docker-version":
            return json.dumps({"Client": {"Version": runtime["client"]},
                               "Server": {"Version": runtime["server"],
                                          "Platform": {"Name": runtime["platform"]}}})
        if key == "python-version":
            return "3.13.1"
        if key == "pip-download":
            dest = Path(argv[argv.index("--dest") + 1])
            (dest / self.pins["harbor"]["artifact"]).write_bytes(WHEEL)
            return ""
        if key == "harbor-version":
            return self.pins["harbor"]["version"]
        if key == "pip-list":
            return json.dumps([{"name": "harbor", "version": self.pins["harbor"]["version"]}])
        if key == "image-inspect":
            ref = argv[-1]
            return json.dumps([ref])
        return ""

    @staticmethod
    def key(argv):
        joined = " ".join(argv)
        if argv[:2] == ["docker", "version"]:
            return "docker-version"
        if argv[:2] == ["docker", "pull"]:
            return "docker-pull"
        if argv[:3] == ["docker", "image", "inspect"]:
            return "image-inspect"
        if "-m pip download" in joined:
            return "pip-download"
        if "-m pip install" in joined:
            return "pip-install"
        if "-m pip list" in joined:
            return "pip-list"
        if "-m venv" in joined:
            return "venv"
        if "importlib.metadata" in joined:
            return "harbor-version"
        if "sys.version_info" in joined:
            return "python-version"
        return joined


class PinTests(unittest.TestCase):
    def test_committed_pins_fail_closed_on_placeholders(self):
        problems = gates.pin_problems(gates.PINS)
        self.assertTrue(any("claude-code" in p and "version" in p for p in problems))
        self.assertTrue(any("image" in p for p in problems))
        self.assertFalse(any(p.startswith("harbor") for p in problems), problems)

    def test_complete_pins_pass(self):
        self.assertEqual(gates.pin_problems(complete_pins()), [])

    def test_image_references(self):
        self.assertIsNone(gates.image_problem(IMAGE))
        self.assertIsNone(gates.image_problem("ghcr.io/o/r:1.0@" + DIGEST))
        self.assertEqual(gates._repo_digest("localhost:5000/x:1@" + DIGEST), ("localhost:5000/x", DIGEST))
        self.assertEqual(gates._repo_digest("python:3.13@" + DIGEST), gates._repo_digest(IMAGE))
        for bad in ("python:latest", "python", "python:3.13", "python@sha256:abc",
                    "python@" + DIGEST.upper(), gates.PLACEHOLDER, ""):
            self.assertIsNotNone(gates.image_problem(bad), bad)

    def test_missing_or_malformed_pins_refuse(self):
        cases = [
            (("runtime", "client"), ""),
            (("runtime", "server"), None),
            (("harbor", "version"), ">=0.27"),
            (("harbor", "version"), "latest"),
            (("harbor", "sha256"), "abc"),
            (("harbor", "artifact"), ""),
        ]
        for path, value in cases:
            pins = complete_pins()
            pins[path[0]][path[1]] = value
            self.assertTrue(gates.pin_problems(pins), (path, value))

    def test_adapter_pins_refuse_floating_or_missing(self):
        for field, value in (("version", "latest"), ("version", "^1.2"), ("version", None),
                             ("artifactDigest", gates.PLACEHOLDER), ("artifactDigest", "md5:x")):
            pins = complete_pins()
            pins["adapters"][0][field] = value
            self.assertTrue(gates.pin_problems(pins), (field, value))
        pins = complete_pins()
        pins["adapters"] = []
        self.assertTrue(gates.pin_problems(pins))

    def test_npm_integrity_is_an_accepted_artifact_digest(self):
        pins = complete_pins()
        pins["adapters"][1]["artifactDigest"] = "sha512-" + "A" * 86 + "=="
        self.assertEqual(gates.pin_problems(pins), [])

    def test_no_image_pinned_refuses(self):
        pins = complete_pins()
        pins["images"] = []
        self.assertTrue(gates.pin_problems(pins))


class ConfigTests(unittest.TestCase):
    def test_probe_config_matches_its_pins(self):
        pins = complete_pins()
        self.assertEqual(gates.config_problems(gates.probe_config(pins), pins), [])

    def test_floating_or_unpinned_image_refuses(self):
        pins = complete_pins()
        for ref in ("python:latest", "python:3.13", "docker.io/library/python@sha256:" + "c" * 64):
            config = gates.probe_config(pins)
            config["environment"] = {"type": "docker", "docker_image": ref}
            self.assertTrue(gates.config_problems(config, pins), ref)

    def test_agent_version_mismatch_missing_or_unknown_refuses(self):
        pins = complete_pins()
        mutations = [
            lambda c: c["agents"][0]["kwargs"].__setitem__("version", "9.9.9"),
            lambda c: c["agents"][0]["kwargs"].pop("version"),
            lambda c: c["agents"][0].pop("kwargs"),
            lambda c: c["agents"].append({"name": "aider", "kwargs": {"version": "1.0.0"}}),
            lambda c: c["agents"].append({"import_path": "x:Y", "kwargs": {"version": "1"}}),
            lambda c: c.__setitem__("agents", []),
        ]
        for mutate in mutations:
            config = gates.probe_config(pins)
            mutate(config)
            self.assertTrue(gates.config_problems(config, pins))

    def test_unexpected_image_key_missing_or_duplicate_agent_refuses(self):
        pins = complete_pins()
        config = gates.probe_config(pins)
        config["environment"] = {"base_image": "python:latest"}
        self.assertTrue(gates.config_problems(config, pins))
        config = gates.probe_config(pins)
        config["agents"].pop()
        self.assertTrue(gates.config_problems(config, pins))
        config = gates.probe_config(pins)
        config["agents"].append(dict(config["agents"][0]))
        self.assertTrue(gates.config_problems(config, pins))
        config = gates.probe_config(pins)
        config["agents"][0]["kwargs"] = ["1.2.3"]
        self.assertTrue(gates.config_problems(config, pins))

    def test_non_object_adapter_pin_refuses(self):
        pins = complete_pins()
        pins["adapters"].append("x")
        self.assertTrue(gates.pin_problems(pins))

    def test_non_mapping_config_refuses(self):
        self.assertTrue(gates.config_problems([], complete_pins()))


class RuntimeTests(unittest.TestCase):
    def test_matching_runtime_passes(self):
        pins = complete_pins()
        check = gates.check_runtime(FakeRunner(pins), pins)
        self.assertEqual(check["outcome"], "pass", check)

    def test_mismatched_missing_or_unreadable_runtime_fails(self):
        pins = complete_pins()
        answers = [
            json.dumps({"Client": {"Version": "29.9.4"}, "Server": {"Version": "29.9.3",
                        "Platform": {"Name": pins["runtime"]["platform"]}}}),
            json.dumps({"Client": {"Version": "29.9.3"}}),
            "not json",
            gates.GateError("docker: command not found"),
        ]
        for answer in answers:
            check = gates.check_runtime(FakeRunner(pins, **{"docker-version": answer}), pins)
            self.assertEqual(check["outcome"], "fail", answer)
            self.assertTrue(check["reason"])


class HarborInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.venv = Path(self.tmp.name) / "venv"

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, pins, **overrides):
        runner = FakeRunner(pins, **overrides)
        return gates.install_harbor(runner, pins, "/opt/py/python3.13", self.venv), runner

    def test_pinned_wheel_installs_only_from_the_verified_file(self):
        pins = complete_pins()
        check, runner = self.install(pins)
        self.assertEqual(check["outcome"], "pass", check)
        install = [c for c in runner.calls if FakeRunner.key(c) == "pip-install"]
        self.assertEqual(len(install), 1)
        self.assertTrue(install[0][-1].endswith(pins["harbor"]["artifact"]))
        self.assertIn("--no-deps", next(c for c in runner.calls if FakeRunner.key(c) == "pip-download"))
        self.assertEqual(check["distributions"], [{"name": "harbor", "version": "0.27.0"}])

    def test_digest_mismatch_fails_before_install(self):
        pins = complete_pins()
        pins["harbor"]["sha256"] = "0" * 64
        check, runner = self.install(pins)
        self.assertEqual(check["outcome"], "fail")
        self.assertIn("sha256", check["reason"])
        self.assertFalse([c for c in runner.calls if FakeRunner.key(c) == "pip-install"])

    def test_installed_version_mismatch_fails(self):
        check, _ = self.install(complete_pins(), **{"harbor-version": "0.28.0"})
        self.assertEqual(check["outcome"], "fail")

    def test_old_python_fails_before_venv(self):
        check, runner = self.install(complete_pins(), **{"python-version": "3.9.6"})
        self.assertEqual(check["outcome"], "fail")
        self.assertFalse([c for c in runner.calls if FakeRunner.key(c) == "venv"])

    def test_command_failure_fails(self):
        check, _ = self.install(complete_pins(), **{"pip-download": gates.GateError("no network")})
        self.assertEqual(check["outcome"], "fail")
        self.assertIn("no network", check["reason"])


class ImageTests(unittest.TestCase):
    def test_images_pulled_by_digest_and_confirmed(self):
        pins = complete_pins()
        runner = FakeRunner(pins)
        check = gates.pull_images(runner, pins)
        self.assertEqual(check["outcome"], "pass", check)
        self.assertIn(["docker", "pull", IMAGE], runner.calls)

    def test_docker_hub_short_name_confirms_the_full_reference(self):
        pins = complete_pins()
        runner = FakeRunner(pins, **{"image-inspect": json.dumps(["python@" + DIGEST])})
        self.assertEqual(gates.pull_images(runner, pins)["outcome"], "pass")

    def test_digest_not_confirmed_fails(self):
        pins = complete_pins()
        runner = FakeRunner(pins, **{"image-inspect": json.dumps(["other@" + DIGEST])})
        self.assertEqual(gates.pull_images(runner, pins)["outcome"], "fail")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.venv = Path(self.tmp.name) / "venv"

    def tearDown(self):
        self.tmp.cleanup()

    def test_passing_gate_record(self):
        pins = complete_pins()
        record = gates.run_gate(FakeRunner(pins), pins, "/opt/py/python3.13", self.venv, "c" * 40)
        self.assertEqual(record["status"], "passed", record)
        self.assertEqual(record["outcome"], "pass")
        self.assertIs(record["executionAuthorization"], False)
        self.assertEqual(record["pinsSha256"], gates.canonical_sha256(pins))
        self.assertEqual([c["id"] for c in record["checks"]],
                         ["pins", "job-config", "runtime", "harbor", "images"])

    def test_failed_runtime_stops_later_checks_and_closes_t007_infeasible(self):
        pins = complete_pins()
        runner = FakeRunner(pins, **{"docker-version": gates.GateError("Cannot connect to the Docker daemon")})
        record = gates.run_gate(runner, pins, "/opt/py/python3.13", self.venv, "c" * 40)
        self.assertEqual(record["status"], "failed")
        self.assertEqual({c["id"]: c["outcome"] for c in record["checks"]},
                         {"pins": "pass", "job-config": "pass", "runtime": "fail",
                          "harbor": "not-run", "images": "not-run"})
        self.assertIn("T007", record["consequence"])
        self.assertIn("infeasible", record["consequence"])
        self.assertEqual(record["laterGates"], {"T006": "not-run", "T005": "not-run", "T004": "not-run"})
        self.assertFalse([c for c in runner.calls if FakeRunner.key(c) in ("venv", "docker-pull")])

    def test_unexpected_exception_is_a_failed_check_not_a_pass(self):
        pins = complete_pins()
        runner = FakeRunner(pins, **{"image-inspect": RuntimeError("boom")})
        record = gates.run_gate(runner, pins, "/opt/py/python3.13", self.venv, "c" * 40)
        self.assertEqual(record["status"], "failed")
        self.assertIn("boom", record["checks"][-1]["reason"])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.evidence = self.dir / "t003.json"

    def tearDown(self):
        self.tmp.cleanup()

    def main(self, *argv, runner=None, pins=None):
        out, err = io.StringIO(), io.StringIO()
        def forbidden(argv, timeout):
            raise AssertionError(f"dry run ran {argv}")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gates.main(list(argv), runner=runner or forbidden, pins=pins or gates.PINS,
                              commit="d" * 40)
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_runs_nothing_and_writes_a_planned_record(self):
        code, out, _ = self.main("--evidence", str(self.evidence))
        self.assertEqual(code, 1)  # the committed pins still hold placeholders
        record = json.loads(self.evidence.read_text())
        self.assertEqual(record["status"], "planned")
        self.assertEqual(record["outcome"], None)
        self.assertTrue(record["pinProblems"])
        self.assertIn("--run", record["ownerCommand"])
        self.assertIn("blocked", out)

    def test_dry_run_with_complete_pins_exits_zero(self):
        code, _, _ = self.main("--evidence", str(self.evidence), pins=complete_pins())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.evidence.read_text())["pinProblems"], [])

    def test_run_refuses_placeholder_pins_without_writing(self):
        code, _, err = self.main("--run", "--python", "/opt/py/python3.13",
                                 "--venv", str(self.dir / "venv"), "--evidence", str(self.evidence))
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", err)
        self.assertFalse(self.evidence.exists())

    def test_run_refuses_a_venv_inside_the_repository_or_existing(self):
        pins = complete_pins()
        (self.dir / "exists").mkdir()
        for venv in (ROOT / ".harbor-venv", self.dir / "exists"):
            code, _, err = self.main("--run", "--python", "/x", "--venv", str(venv),
                                     "--evidence", str(self.evidence), pins=pins)
            self.assertEqual(code, 2, venv)
            self.assertFalse(self.evidence.exists())

    def test_run_refuses_to_overwrite_a_final_record(self):
        pins = complete_pins()
        self.evidence.write_text(json.dumps({"status": "failed"}))
        code, _, err = self.main("--run", "--python", "/x", "--venv", str(self.dir / "venv"),
                                 "--evidence", str(self.evidence), pins=pins)
        self.assertEqual(code, 2)
        self.assertIn("final", err)

    def test_dry_run_refuses_to_overwrite_a_final_record(self):
        self.evidence.write_text(json.dumps({"status": "passed"}))
        code, _, err = self.main("--evidence", str(self.evidence))
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(self.evidence.read_text())["status"], "passed")

    def test_malformed_job_config_is_a_recorded_failure(self):
        pins = complete_pins()
        config = {"agents": [{"name": "codex", "kwargs": "1.2.3"}]}
        record = gates.run_gate(FakeRunner(pins), pins, "/x", self.dir / "venv", "c" * 40, config=config)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["checks"][1]["outcome"], "fail")

    def test_unwritable_evidence_prints_the_record(self):
        pins = complete_pins()
        code, _, err = self.main("--run", "--python", "/x", "--venv", str(self.dir / "venv"),
                                 "--evidence", str(self.dir / "missing" / "t003.json"),
                                 runner=FakeRunner(pins), pins=pins)
        self.assertEqual(code, 1)
        self.assertIn('"status": "passed"', err)

    def test_unreadable_existing_record_refuses(self):
        for text in ("garbage", "[]"):
            self.evidence.write_text(text)
            code, _, _ = self.main("--evidence", str(self.evidence))
            self.assertEqual(code, 2)
            self.assertEqual(self.evidence.read_text(), text)

    def test_run_without_python_or_venv_refuses(self):
        code, _, _ = self.main("--run", "--evidence", str(self.evidence), pins=complete_pins())
        self.assertEqual(code, 2)
        self.assertFalse(self.evidence.exists())

    def test_run_writes_the_gate_record(self):
        pins = complete_pins()
        code, _, _ = self.main("--run", "--python", "/opt/py/python3.13", "--venv", str(self.dir / "venv"),
                               "--evidence", str(self.evidence), runner=FakeRunner(pins), pins=pins)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.evidence.read_text())["status"], "passed")

    def test_committed_evidence_is_the_current_dry_run_plan(self):
        committed = json.loads(gates.EVIDENCE.read_text())
        self.assertEqual(committed["status"], "planned")
        self.assertEqual(committed["pinsSha256"], gates.canonical_sha256(gates.PINS))


if __name__ == "__main__":
    unittest.main()
