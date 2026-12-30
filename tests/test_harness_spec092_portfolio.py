# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 T012 portfolio validation: one offline chain over U1, U2, U4 and G1 to G8,
the REQ-014 boundary checks, the REQ-015 import and licence checks and the REQ-016 secret
check. Offline: synthetic doubles and temporary directories only; nothing is launched."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import harness_components as hc
from agent_braid import harness_config_lint as cl
from agent_braid import harness_experience as exp
from agent_braid import harness_integrity as hg
from agent_braid import harness_host_codex as codex
from agent_braid import harness_hooks as hh
from agent_braid import harness_hosts_native as native
from agent_braid import harness_lifecycle as hl
from agent_braid import harness_search as hs
from agent_braid import harness_skill_admission as sa
from agent_braid.system_one import thaw

from tests import spec065_records
from tests import test_harness_config_lint as tcl
from tests import test_harness_hooks as thk
from tests import test_harness_search as tsearch
from tests import test_skill_gate_lint as tgate
from tests.test_harness_promotion import HUMAN, IDENTITY, SCOPE
from tests.test_harness_refinement import done, make_policy, proposal

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "5d20247d"
PROTECTED_AT_BASE = (
    "agent_braid/harness_containment_macos.py", "agent_braid/harness_lab.py",
    "agent_braid/harness_host_claude.py", "agent_braid/harness_transport_claude.py",
    "agent_braid/harness_quota.py")
# SPEC-065 T012 (owner decisions of 2026-12-13 and 2026-12-15) re-qualified harness_containment_macos.py and
# harness_host_claude.py on purpose; its record has the sha256 they had then. After the withdrawal of 2026-12-29 the files
# change again, and each change has a record in evidence/post-withdrawal/ (tests/spec065_records.py follows them). A
# protected path that is in neither must still equal its bytes at BASE_COMMIT.
T012_EVIDENCE = ROOT / "specs/065-native-claude-containment/evidence/requal/t012-review-fixes-20261214.json"
NEW_MODULES = ("harness_integrity", "harness_skill_admission", "harness_config_lint")
CHANGED_MODULES = NEW_MODULES + ("harness_search", "harness_host_codex", "harness_refinement")
# Synthetic secret-like token, assembled at run time so no scanner flags this file.
TOKEN = "sk-" + "A1b2C3d4" * 3
G = "guidance/general.md"


def git(*args: str) -> bytes | None:
    """Bytes of a git command in the repository, or None when git or the commit is absent."""
    if shutil.which("git") is None:
        return None
    try:
        done_ = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done_.stdout if done_.returncode == 0 else None


def t012_accepted_hashes() -> dict[str, str]:
    """``{path: sha256}`` of the protected files SPEC-065 T012 changes, from its evidence record."""
    recorded = json.loads(T012_EVIDENCE.read_text())["protectedPathsChangedByT012"]
    assert set(recorded) <= set(PROTECTED_AT_BASE), "T012 may only change what SPEC-065 owns"
    return recorded


def accepted_hashes() -> dict[str, str]:
    """``{path: sha256}`` of the protected files that a record lets differ from BASE_COMMIT, by the newest record of each."""
    now = spec065_records.current_hashes()
    changed = {path for record in spec065_records.post_withdrawal_records() for path in record["files"]}
    return t012_accepted_hashes() | {path: now[path] for path in PROTECTED_AT_BASE if path in changed}


def protected_file_ok(path: str, data: bytes, base: bytes, accepted: dict[str, str]) -> bool:
    """A protected file is acceptable when it equals its bytes at BASE_COMMIT or, for a path that a SPEC-065 record
    changes, when its sha256 is the one of the newest record."""
    if path in accepted:
        return sha256(data).hexdigest() == accepted[path]
    return data == base


def base_available() -> bool:
    return git("cat-file", "-e", f"{BASE_COMMIT}^{{commit}}") is not None


FACTS = {"callers": "cli.main calls run()", "affected_api": "run(spec)",
         "user_instruction": "fix the crash " + TOKEN}


def walk(value):
    """Yield every dict nested in a plain structure."""
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from walk(item)


def authorization_violations(records: list) -> list:
    """Records (or nested dicts) whose executionAuthorization is absent at the top or not False."""
    bad = [r for r in records if r.get("executionAuthorization") is not False]
    for record in records:
        bad += [n for n in walk(record) if "executionAuthorization" in n
                and n["executionAuthorization"] is not False]
    return bad


def leaks(outputs: list) -> list:
    """Outputs that hold the token, its tail or its SHA-256."""
    digest = sha256(TOKEN.encode()).hexdigest()
    return [o for o in outputs if TOKEN in o or TOKEN[3:] in o or digest in o]


def run_chain() ->tuple[dict, list, list]:
    """Run U1, U2, U4 and G1 to G8 together; return (observations, records, raw outputs)."""
    obs: dict = {}
    records: list = []   # every record or result dict the new functions emitted
    outputs: list = []   # everything serialized or printed, for the secret check

    # U1 and U2: an all-failed round, then a rejected first attempt that feeds back.
    manifest, policy = make_policy()
    boom = RuntimeError("boom " + TOKEN)
    lab = tsearch.Lab(manifest, {(1, s, 1): boom for s in (1, 2, 3)}, {"base": done(0)})
    wire = lab.run(tsearch.make_plan(manifest, policy, width=3, compose=False), policy).to_dict()
    obs["u1"] = (wire["decision"], tuple(wire["reasons"]), wire["counts"]["proposerFailed"])
    records.append(wire)
    mixed = proposal(manifest, "general", {G: b"in surface\n", "guidance/nope.md": TOKEN.encode()},
                     rationale="free text " + TOKEN)
    lab = tsearch.Lab(manifest, {(1, 1, 1): mixed, (1, 1, 2): proposal(manifest, "general", {G: b"g\n"})},
                      {"base": done(0), (G,): done(500_000)})
    wire = lab.run(tsearch.make_plan(manifest, policy, width=1, compose=False, proposalRetries=1,
                                     transportRetries=1), policy).to_dict()
    feedback = lab.contexts[1].retry_feedback
    obs["u2"] = (wire["format"], feedback.reason, len(feedback.in_surface),
                 lab.contexts[0].retry_feedback)
    records.append(wire)
    outputs += [repr(c) for c in lab.contexts] + [repr(feedback)]

    # U4: per-attempt isolation environments and the registry refusal.
    registry = codex.AttemptEnvRegistry()
    envs = [codex.attempt_env(f"/w/attempt-{i}", "/u/.codex") for i in (1, 2)]
    for index, env in enumerate(envs, 1):
        registry.register(f"a{index}", env)
    try:
        registry.register("a3", codex.attempt_env("/w/attempt-1/b", "/u/.codex"))
        overlap = "accepted"
    except codex.CodexHostError as refusal:
        overlap = refusal.reason
    obs["u4"] = (overlap, all(name in codex.ENV_ALLOWED for env in envs for name, _ in env))
    outputs.append(repr(envs))

    # G1 to G4 through a real C6 hook set (the adapter result goes through harness_hooks).
    gate, stop = hg.FactGate(), hg.StopState()
    seen: list = []

    def keep(record: dict) -> dict:
        seen.append(record)
        return hg.to_hook_result(record)

    def g1(_ctx, event):
        return keep(hg.integrity_guard(thaw(event["payload"])))

    def g3(_ctx, event):
        # hook payloads are flat: the caller's handler unflattens "facts.<key>" entries
        payload = thaw(event["payload"])
        facts = {k[6:]: payload.pop(k) for k in list(payload) if k.startswith("facts.")}
        return keep(gate.decide({**payload, "facts": facts} if facts else payload))

    def g4(_ctx, event):
        return keep(hg.stop_check(thaw(event["payload"]), stop))

    entries = [{"id": "g1-integrity", "events": ["PreToolUse"], "priority": 1, "onFailure": "deny"},
               {"id": "g3-factgate", "events": ["PreToolUse"], "priority": 2, "onFailure": "deny"},
               {"id": "g4-stopcheck", "events": ["Stop"], "priority": 3, "onFailure": "deny"}]
    limits = {"maxEvents": 16, "maxDispatches": 32, "maxDepth": 2, "timeoutMs": 100,
              "maxPayloadBytes": 2048}
    hookset = thk.compile_spec(thk.make_spec(entries=entries, limits=limits))
    turn = {"turn_id": "t1", "text": "Is this fine? " + TOKEN + "?", "stop_hook_active": False,
            "require_report": True, "require_evidence": True}
    good = {**turn, "turn_id": "t2",
            "text": "Report: fixed. See evidence/t012.json\n"}
    pre = [{"tool": "Edit", "path": "pyproject.toml"},
           {"tool": "Edit", "path": "agent_braid/core.py"},
           {"tool": "Edit", "path": "agent_braid/core.py",
            **{f"facts.{k}": v for k, v in FACTS.items()}},
           {"tool": "Bash", "command": "git push --force origin main  # " + TOKEN}]
    events = [{"eventId": f"e-{i}", "seq": i, "event": "PreToolUse", "payload": p}
              for i, p in enumerate(pre)]
    events += [{"eventId": "e-4", "seq": 4, "event": "Stop", "payload": turn},
               {"eventId": "e-5", "seq": 5, "event": "Stop", "payload": good}]
    result = hh.run_events(hookset, events, handlers={"g1-integrity": g1, "g3-factgate": g3,
                                                      "g4-stopcheck": g4},
                           ledger=hh.ReplayLedger()).to_dict()
    obs["hooks"] = tuple(row["decision"] for row in result["events"])
    obs["g1g3g4"] = tuple((r["guard"], r["decision"], r["reason"]) for r in seen)
    obs["c6"] = (result["admission"], result["nativeExecution"])
    records += seen + [result]
    outputs.append(json.dumps(result))

    # G2: hidden Unicode around the token; findings carry class and index only.
    text = "note ‮" + TOKEN + "​ end"
    scan = hg.hidden_unicode(text, return_text=False)
    obs["g2"] = (scan["clean"], tuple((f["class"], f["index"]) for f in scan["findings"]))
    records.append(scan)

    # G5 and G6: admission, a threshold and a quarantined experience entry.
    corpus = json.loads((ROOT / "tests/fixtures/spec092-skill-admission.json").read_text(encoding="utf-8"))
    request = next(c["request"] for c in corpus["cases"] if c["id"] == "c01")
    admitted = sa.admit_skill(request + " " + TOKEN, corpus["skills"])
    obs["g5"] = (admitted["outcome"], admitted.get("skill"))
    records.append(admitted)
    state, checkpoint = sa.context_checkpoint(sa.CheckpointState(), 92, 100)
    obs["g6"] = None if checkpoint is None else checkpoint["threshold"]
    if checkpoint is not None:
        records.append(checkpoint)
        store = exp.ExperienceStore().add(sa.checkpoint_proposal(checkpoint, "ckpt-1", 7), 7)
        entry = store.get("ckpt-1")
        served = store.query({"taskStartedAt": 100, **entry.data["applicability"]})
        obs["g6"] = (checkpoint["threshold"], entry.state, served.served)
        assert entry.executionAuthorization is False
        outputs.append(json.dumps(entry.to_dict()))
    outputs.append(json.dumps(admitted))

    # G7: lint a settings file holding the token, then a changed hook reaching check_drift.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "settings.json").write_text(
            '{"permissions": {"allow": ["Bash(*)"]}, "api_key": "' + TOKEN + '"}\n', encoding="utf-8")
        report = cl.lint_paths(tmp, ["settings.json"])
        obs["g7"] = tuple(sorted((f["rule"], f["line"]) for f in report["findings"]))
        secret_rows = [f for f in report["findings"] if f["rule"] == "secret-like"]
        obs["g7len"] = tuple(f.get("length") for f in secret_rows)
        records.append(report)
        outputs.append(json.dumps(report))
        base = IDENTITY["toolSetSha256"]
        installed = dict(IDENTITY, toolSetSha256=cl.fold_tool_set(
            base, cl.hook_fingerprint(tcl.hooks_json("echo ok"))))
        changed = dict(IDENTITY, toolSetSha256=cl.fold_tool_set(
            base, cl.hook_fingerprint(tcl.hooks_json("echo changed"))))
        (root / "life").mkdir()
        hl.install(root / "life", opt_in=True, operator=HUMAN, scope=SCOPE, host="claude",
                   identity=installed, at=1)
        obs["g7drift"] = (hl.check_drift(root / "life", installed, at=2),
                          hl.check_drift(root / "life", changed, at=3))

    # G8: the shipped skills pass, a planted ungated publish line fails, a negated one passes.
    shipped = [(p.name, tgate.lint_text(p.read_text(encoding="utf-8"))) for p in tgate.skill_files()]
    obs["g8"] = (sum(len(rows) for _, rows in shipped),
                 len(tgate.lint_text("Publish the report to the team channel.\n")),
                 len(tgate.lint_text("Never publish the report.\n")))
    outputs.append(json.dumps(obs, default=repr))
    outputs += [json.dumps(r, default=repr) for r in records]
    return obs, records, outputs


EXPECTED = {
    "u1": ("inconclusive", ("no-scored-candidate",), 3),
    "u2": ("braid-harness-search-result/v0.2", "path-outside-surface", 1, None),
    "u4": ("attempt-env-shared", True),
    "hooks": ("deny", "deny", "allow", "deny", "deny", "allow"),
    "g1g3g4": (("integrity_guard", "deny", "protected-config"),
               ("fact_gate", "deny", "facts-required"),
               ("integrity_guard", "allow", "ok"), ("fact_gate", "deny", "facts-required"),
               ("integrity_guard", "allow", "ok"), ("fact_gate", "allow", "ok"),
               ("integrity_guard", "deny", "force-push"), ("fact_gate", "allow", "not-a-mutation"),
               ("stop_check", "deny", "chat-question"), ("stop_check", "allow", "ok")),
    "c6": ({"state": "blocked", "blocker": "no-containment-qualification"}, False),
    "g2": (False, (("bidi-control", 5), ("zero-width", 6 + len(TOKEN)))),
    "g5": ("admitted", "database-migration-review"),
    "g6": ("0.90", "quarantined", ()),
    "g7": (("broad-allow", 1), ("secret-like", 1)),
    "g7len": (len(TOKEN),),
    "g7drift": ([], ["stale-tool"]),
    "g8": (0, 1, 0),
}


class ChainTests(unittest.TestCase):
    def test_the_chain_runs_u1_u2_u4_and_g1_to_g8_together_offline(self):
        self.maxDiff = None
        obs, _records, _outputs = run_chain()
        self.assertEqual(obs, EXPECTED)

    def test_the_chain_is_deterministic(self):
        first, second = run_chain(), run_chain()
        self.assertEqual(first[0], second[0])
        self.assertEqual(first[2], second[2])

    def test_each_removed_guard_is_detected(self):
        allow = {"format": hg.FORMAT, "guard": "x", "decision": "allow", "reason": "ok",
                 "executionAuthorization": False}
        mutations = {
            "g1": (hg, "integrity_guard", lambda event: dict(allow, guard="integrity_guard")),
            "g2": (hg, "hidden_unicode", lambda text, **kw: {"clean": True, "findings": []}),
            "g4": (hg, "stop_check", lambda turn, state: dict(allow, guard="stop_check")),
            "g5": (sa, "admit_skill", lambda request, skills: {"outcome": "abstained"}),
            "g6": (sa, "context_checkpoint", lambda state, used, window: (state, None)),
            "g7-lint": (cl, "lint_paths", lambda root, paths: {"findings": []}),
            "g7-fold": (cl, "fold_tool_set", lambda tool, fingerprint: tool),
            "g8": (tgate, "lint_text", lambda text: []),
            "u2": (hs, "_in_surface_hashes", lambda proposed, manifest: ()),
            "u4": (codex.AttemptEnvRegistry, "register", lambda self, attempt_id, env: None),
        }
        for name, (owner, attribute, replacement) in mutations.items():
            with self.subTest(removed=name), mock.patch.object(owner, attribute, replacement):
                obs, _, _ = run_chain()
                self.assertNotEqual(obs, EXPECTED, name)

    def test_the_removed_fact_gate_is_detected(self):
        def permissive(self, event):
            return {"format": hg.FORMAT, "guard": "fact_gate", "decision": "allow",
                    "reason": "ok", "executionAuthorization": False}
        with mock.patch.object(hg.FactGate, "decide", permissive):
            self.assertNotEqual(run_chain()[0], EXPECTED)

    def test_every_record_denies_execution_authorization(self):
        _obs, records, _outputs = run_chain()
        self.assertGreaterEqual(len(records), 14)
        self.assertEqual(authorization_violations(records), [])

    def test_no_secret_like_token_or_its_hash_is_in_any_output(self):
        _obs, _records, outputs = run_chain()
        self.assertGreater(len(outputs), 10)
        self.assertEqual(leaks(outputs), [])

    def test_the_authorization_and_secret_checks_can_fail(self):
        record = {"guard": "x", "executionAuthorization": False}
        self.assertEqual(authorization_violations([record]), [])
        self.assertTrue(authorization_violations([{**record, "executionAuthorization": True}]))
        self.assertTrue(authorization_violations([{"guard": "x"}]))
        self.assertTrue(authorization_violations([{**record, "nested": {"executionAuthorization": 1}}]))
        self.assertEqual(leaks(["clean"]), [])
        self.assertTrue(leaks(["x " + TOKEN]))
        self.assertTrue(leaks(["x " + sha256(TOKEN.encode()).hexdigest()]))


class BoundaryTests(unittest.TestCase):
    def test_the_four_unhashed_files_equal_the_hashes_of_their_newest_record(self):
        # ``UNHASHED`` names the bytes of the withdrawn qualification; it starts the chain that the records follow
        current = spec065_records.current_hashes()
        self.assertEqual(set(native.UNHASHED), {"harness_manifest.py", "harness_context.py",
                                                "harness_observation.py", "system_one.py"})
        for name in native.UNHASHED:
            actual = sha256((ROOT / "agent_braid" / name).read_bytes()).hexdigest()
            self.assertEqual(actual, current[f"agent_braid/{name}"], name)

    def test_the_five_hashed_files_equal_their_bytes_at_the_base_commit(self):
        if not base_available():
            self.skipTest(f"git or commit {BASE_COMMIT} is not available here")
        accepted = accepted_hashes()
        for path in PROTECTED_AT_BASE:
            with self.subTest(path=path):
                data = (ROOT / path).read_bytes()
                self.assertTrue(protected_file_ok(path, data, git("show", f"{BASE_COMMIT}:{path}"), accepted),
                                f"{path} differs from {BASE_COMMIT} and from the newest SPEC-065 record")

    def test_only_the_recorded_modules_are_exempt_and_the_exemption_is_exact(self):
        # SPEC-065 T012: the containment module and, since the owner decision of 2026-12-15 (D1), the host module.
        # The corrections after the withdrawal changed the same two, the transport, the runner and the quota gate
        self.assertEqual(set(accepted_hashes()), {"agent_braid/harness_containment_macos.py",
                                                  "agent_braid/harness_lab.py",
                                                  "agent_braid/harness_host_claude.py",
                                                  "agent_braid/harness_transport_claude.py",
                                                  "agent_braid/harness_quota.py"})
        for path, recorded in accepted_hashes().items():
            self.assertEqual(sha256((ROOT / path).read_bytes()).hexdigest(), recorded, path)

    def test_the_files_of_spec065_have_the_hash_of_their_newest_record(self):
        current = spec065_records.current_hashes()
        # the twelve pinned files and the input that the environment hash got after the withdrawal
        self.assertEqual(set(current) - set(spec065_records.qualified_hashes()), {"agent_braid/subscription_route.py"})
        self.assertEqual(len(current), 13)
        self.assertLessEqual({f"agent_braid/{name}" for name in native.mac._component_hashes()}, set(current))
        for path, recorded in current.items():
            with self.subTest(path=path):
                self.assertEqual(sha256((ROOT / path).read_bytes()).hexdigest(), recorded)

    def test_a_record_that_does_not_follow_the_chain_is_an_error(self):
        path, other = "agent_braid/harness_quota.py", "agent_braid/harness_lab.py"

        def record(sequence, before, after, **over):
            return {"recordVersion": spec065_records.RECORD_VERSION, "sequence": sequence, "qualification": "none",
                    "executionAuthorization": False,
                    "files": {path: {"sha256Before": before, "sha256After": after}}} | over
        start = {path: "a", other: "z"}
        first, second = record(1, "a", "b"), record(2, "b", "c")
        self.assertEqual(spec065_records.follow([second, first], start), {path: "c", other: "z"})
        added = record(1, "a", "b", environmentInputsAdded={"n.py": "n"})
        changed = record(2, "", "", files={"n.py": {"sha256Before": "n", "sha256After": "o"}})
        self.assertEqual(spec065_records.follow([added, changed], start), {path: "b", other: "z", "n.py": "o"})
        for label, records in (("added again", [added, record(2, "b", "c", environmentInputsAdded={"n.py": "x"})]),
                               ("added but pinned", [record(1, "a", "b", environmentInputsAdded={other: "x"})]),
                               ("gap", [record(2, "a", "b")]), ("repeated", [first, record(1, "b", "c")]),
                               ("wrong before", [first, record(2, "a", "c")]), ("no change", [record(1, "a", "a")]),
                               ("unknown file", [record(1, "a", "b", files={"x.py": {"sha256Before": "a", "sha256After": "b"}})]),
                               ("qualification", [record(1, "a", "b", qualification="issued")]),
                               ("authorization", [record(1, "a", "b", executionAuthorization=True)])):
            with self.subTest(label), self.assertRaises(ValueError):
                spec065_records.follow(records, start)

    def test_a_byte_change_to_any_protected_file_still_fails(self):
        accepted = accepted_hashes()
        for path in PROTECTED_AT_BASE:
            with self.subTest(path=path):
                data = (ROOT / path).read_bytes()
                # ``base`` stands for the bytes at BASE_COMMIT: unchanged files equal them, the recorded ones ignore them
                self.assertTrue(protected_file_ok(path, data, data, accepted))
                self.assertFalse(protected_file_ok(path, data + b"\n", data, accepted))
                self.assertFalse(protected_file_ok(path, data[:-1], data, accepted))

    def test_plugin_hook_files_equal_their_bytes_at_the_base_commit(self):
        if not base_available():
            self.skipTest(f"git or commit {BASE_COMMIT} is not available here")
        listing = git("ls-tree", "-r", "--name-only", BASE_COMMIT, "integrations/agent-braid/plugin")
        base_hooks = sorted(p for p in listing.decode().split("\n") if "hook" in p.lower())
        self.assertTrue(base_hooks)
        now = sorted(p.relative_to(ROOT).as_posix()
                     for p in (ROOT / "integrations/agent-braid/plugin").rglob("*")
                     if p.is_file() and "hook" in p.relative_to(ROOT).as_posix().lower())
        self.assertEqual(now, base_hooks)
        for path in base_hooks:
            with self.subTest(path=path):
                self.assertEqual((ROOT / path).read_bytes(), git("show", f"{BASE_COMMIT}:{path}"))

    def test_c6_admission_is_blocked_for_every_effect_class(self):
        state, blocker = hc.derive_admission("C6", "E0")
        self.assertEqual((state, blocker), ("blocked", "no-containment-qualification"))
        for effect in ("E0", "E1", "E2", "E3"):
            try:
                result = hc.derive_admission("C6", effect)
            except Exception:
                continue   # an effect class the derivation refuses is not admitted either
            self.assertEqual(result[0], "blocked", effect)

    def test_no_native_wiring_flag_changed(self):
        self.assertIs(codex.NATIVE_DISPATCH_QUALIFIED, False)


class ImportAndLicenceTests(unittest.TestCase):
    FORBIDDEN = {"socket", "ssl", "subprocess", "urllib", "http", "ftplib", "smtplib",
                 "asyncio", "multiprocessing", "ctypes", "requests"}

    @staticmethod
    def imports(path: Path) -> list[tuple[int, str | None]]:
        found = []
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found += [(0, alias.name.split(".")[0]) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                found.append((node.level, (node.module or "").split(".")[0] or None))
        return found

    def check(self, name: str, seen: set) -> None:
        if name in seen:
            return
        seen.add(name)
        for level, module in self.imports(ROOT / "agent_braid" / f"{name}.py"):
            if level:   # relative import inside the package: judge that module too
                if module:
                    self.check(module, seen)
            elif module in ("agent_braid",):
                continue
            else:
                self.assertIn(module, sys.stdlib_module_names, f"{name} imports {module}")

    def test_changed_and_new_modules_import_only_the_standard_library_and_the_package(self):
        seen: set = set()
        for name in CHANGED_MODULES:
            self.check(name, seen)
        self.assertTrue(set(CHANGED_MODULES) <= seen)

    def test_new_modules_use_no_network_process_or_model_module(self):
        for name in NEW_MODULES:
            modules = {m for _, m in self.imports(ROOT / "agent_braid" / f"{name}.py")}
            self.assertFalse(modules & self.FORBIDDEN, name)

    def test_third_party_names_each_mit_source_with_its_commit_and_the_harness2_range(self):
        text = (ROOT / "docs/development/THIRD_PARTY.md").read_text(encoding="utf-8")
        for needle in ("affaan-m/ECC", "4adeee6732a12d1540f49a4d50a38ce8c97f9a53",
                       "Gn0m0-dei/the-forgerdr", "252bc964184966f59d4f94dfc753d0580287d55a",
                       "1cfe254..6868817", "Apache-2.0", "MIT", "agent_braid/harness_search.py"):
            self.assertIn(needle, text)
        self.assertNotIn("osint-investigation` folder is used", text)


if __name__ == "__main__":
    unittest.main()
