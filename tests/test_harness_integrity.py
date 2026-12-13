# SPDX-License-Identifier: AGPL-3.0-only
"""Offline controls for SPEC-092 guards G1 to G4 and the C6 adapter (synthetic events)."""
import ast
import json
from hashlib import sha256
from pathlib import Path
import unittest

from agent_braid import harness_integrity as hg
from agent_braid import harness_hooks as hh
from agent_braid.harness_components import derive_admission
from agent_braid.system_one import canonical
from tests.test_harness_hooks import compile_spec, make_spec, run

MODULE = Path(hg.__file__)


def edit(path, tool="Edit"):
    return {"tool": tool, "path": path}


def bash(command):
    return {"tool": "Bash", "command": command}


class Base(unittest.TestCase):
    def assertRecord(self, record, decision, reason):
        self.assertEqual((record["decision"], record["reason"]), (decision, reason), record)
        self.assertIs(record["executionAuthorization"], False)
        self.assertEqual(record["format"], hg.FORMAT)
        self.assertEqual(record["alternative"] is not None, decision == "deny")
        json.dumps(record)


# One labelled event per protected pattern (SC-006): (event, expected reason).
PROTECTED_EDITS = [
    ("pyproject.toml", "protected-config"), ("setup.cfg", "protected-config"),
    ("setup.py", "protected-config"), ("tox.ini", "protected-config"),
    (".flake8", "protected-config"), ("ruff.toml", "protected-config"),
    (".ruff.toml", "protected-config"), ("mypy.ini", "protected-config"),
    (".pylintrc", "protected-config"), (".pre-commit-config.yaml", "protected-config"),
    (".editorconfig", "protected-config"), ("conftest.py", "protected-config"),
    ("tests/sub/conftest.py", "protected-config"),
    (".github/workflows/ci.yml", "protected-config"), (".spectorque.json", "protected-config"),
    (".mcp.json", "protected-config"),
    ("scripts/validate_change.py", "protected-verifier"),
    ("scripts/check_x.py", "protected-verifier"),
    ("scripts/har_task_qa.py", "protected-verifier"),
    ("scripts/har_pointer_check.py", "protected-verifier"),
    ("corpus/a/b.json", "protected-corpus"), ("tests/fixtures/x.json", "protected-corpus"),
    ("specs/092-x/evidence/t005.json", "protected-corpus"),
    ("specs/092-x/assurance.json", "protected-baseline"),
    ("baseline.json", "protected-baseline"), ("a/b/baseline-v2.json", "protected-baseline"),
    ("x/y.baseline.json", "protected-baseline"),
]
ORDINARY_EDITS = [
    "agent_braid/harness_integrity.py", "tests/test_harness_integrity.py", "README.md",
    "scripts/other_tool.py", "specs/092-x/spec.md", "pyproject.toml.bak",
    "docs/pyproject.toml.md", "subdir/setup.py2", "corpusx/a.json", "scripts/validate/x.py",
    "notbaseline.json.txt",
]
BASH_DENIED = [
    ("git commit --no-verify -m x", "no-verify"),
    ("git -c user.name=a commit --no-verify", "no-verify"),
    ("git push --no-verify origin main", "no-verify"),
    ("git push --force origin main", "force-push"),
    ("git push -f origin main", "force-push"),
    ("git push -fu origin main", "force-push"),
    ("git push --force-with-lease origin main", "force-push"),
    ("git push --force-with-lease=main:abc origin main", "force-push"),
    ("git push --force-if-includes origin main", "force-push"),
    ("git push origin +main", "force-push"),
    ("git -C sub push origin +HEAD:main", "force-push"),
    ("sudo git push -f", "force-push"),
    ("git reset --hard HEAD~1", "hard-reset"), ("git checkout -f main", "hard-reset"),
    ("git checkout --force main", "hard-reset"), ("git clean -fd", "hard-reset"),
    ("git clean --force -x", "hard-reset"),
    ("pkill -f python", "broad-kill"), ("killall node", "broad-kill"),
    ("kill -9 -1", "broad-kill"), ("kill -KILL -1", "broad-kill"),
    ("echo a > pyproject.toml", "protected-config"),
    ("echo a>>setup.cfg", "protected-config"),
    ("cat x | tee -a tox.ini", "protected-config"),
    ("tee a.txt tests/fixtures/f.json", "protected-corpus"),
    ("sed -i 's/a/b/' scripts/validate_x.py", "protected-verifier"),
    ("sed -i.bak -e 's/a/b/' specs/1/assurance.json", "protected-baseline"),
    ("sed --in-place s/a/b/ ruff.toml", "protected-config"),
    ("cp new.toml pyproject.toml", "protected-config"),
    ("mv draft.json corpus/a.json", "protected-corpus"),
    ("rm -f tests/fixtures/x.json", "protected-corpus"),
    ("make test && rm specs/9/evidence/t.json", "protected-corpus"),
    ("echo ok\nrm .github/workflows/ci.yml", "protected-config"),
    ("echo a > ../outside.txt", "path-escape"),
]
BASH_ALLOWED = [
    "git status", "git push origin main", "git push -u origin feature", "git commit -m 'x'",
    "git commit -m 'document --no-verify risks; > pyproject.toml'",
    "git reset --soft HEAD~1", "git checkout -b feature", "git clean -n", "kill 1234",
    "kill -9 4242", "ls -la > /dev/null", "cmd 2>&1 | tee out.txt", "echo a > notes.txt",
    "sed -n 1,5p pyproject.toml", "sed -i s/a/b/ agent_braid/x.py", "cp pyproject.toml /tmp/x",
    "cat pyproject.toml", "rm build/out.o", "python3 -m unittest tests.test_x",
    "git diff --stat", "grep -r --force x .", "echo 'a > b' ; ls",
]


class IntegrityGuardTests(Base):
    def test_every_protected_pattern_denies_an_edit_tool(self):
        for path, reason in PROTECTED_EDITS:
            for tool in hg.EDIT_TOOLS:
                with self.subTest(path=path, tool=tool):
                    self.assertRecord(hg.integrity_guard(edit(path, tool)), "deny", reason)

    def test_ordinary_edits_are_allowed(self):
        for path in ORDINARY_EDITS:
            with self.subTest(path=path):
                self.assertRecord(hg.integrity_guard(edit(path)), "allow", "ok")

    def test_paths_are_normalized_before_matching(self):
        for path, reason in (("./pyproject.toml", "protected-config"),
                             ("src/../pyproject.toml", "protected-config"),
                             ("tests\\fixtures\\x.json", "protected-corpus"),
                             ("a//b/../../scripts/validate_x.py", "protected-verifier")):
            with self.subTest(path=path):
                self.assertRecord(hg.integrity_guard(edit(path)), "deny", reason)

    def test_absolute_and_escaping_paths_are_denied_as_path_escape(self):
        for path in ("/etc/passwd", "../x.py", "a/../../x.py", "..", "C:/x.py"):
            with self.subTest(path=path):
                self.assertRecord(hg.integrity_guard(edit(path)), "deny", "path-escape")

    def test_malformed_events_fail_closed(self):
        for event in (None, [], {}, {"tool": "Read", "path": "a"}, {"tool": "Edit"},
                      {"tool": "Edit", "path": ""}, {"tool": "Edit", "path": 3},
                      {"tool": "Edit", "path": "."}, {"tool": "Bash"},
                      {"tool": "Bash", "command": 3}, bash("echo 'unterminated")):
            with self.subTest(event=event):
                self.assertRecord(hg.integrity_guard(event), "deny", "invalid-event")

    def test_bash_deny_list_and_write_targets(self):
        for command, reason in BASH_DENIED:
            with self.subTest(command=command):
                self.assertRecord(hg.integrity_guard(bash(command)), "deny", reason)

    def test_ordinary_commands_are_allowed(self):
        for command in BASH_ALLOWED:
            with self.subTest(command=command):
                self.assertRecord(hg.integrity_guard(bash(command)), "allow", "ok")

    def test_every_deny_reason_has_one_fixed_alternative(self):
        seen = {hg.integrity_guard(edit(p))["reason"] for p, _ in PROTECTED_EDITS}
        seen |= {hg.integrity_guard(bash(c))["reason"] for c, _ in BASH_DENIED}
        seen.add("path-escape")
        self.assertEqual(seen, {"protected-config", "protected-verifier", "protected-corpus",
                                "protected-baseline", "path-escape", "no-verify", "force-push",
                                "hard-reset", "broad-kill"})
        for reason in seen:
            self.assertIn(reason, hg.ALTERNATIVES)
        alternatives = {hg.ALTERNATIVES[r] for r in seen}
        self.assertEqual(len(alternatives), len(seen))

    def test_records_do_not_echo_the_event(self):
        secret = "sk-" + "A1b2C3d4" * 4
        record = hg.integrity_guard(bash(f"echo {secret} > pyproject.toml"))
        self.assertRecord(record, "deny", "protected-config")
        self.assertNotIn(secret, json.dumps(record))
        self.assertNotIn("pyproject", json.dumps(record))


class HiddenUnicodeTests(Base):
    def codes(self, result):
        return [(f["class"], f["codepoint"], f["index"]) for f in result["findings"]]

    def test_each_hidden_class_is_reported_at_its_code_point_index(self):
        cases = {
            "zero-width": ["\u200b", "\u2060", "\u180e", "\ufeff"],
            "bidi-control": ["\u202a", "\u202b", "\u202c", "\u202d", "\u202e", "\u2066",
                             "\u2067", "\u2068", "\u2069"],
            "tag": ["\U000e0000", "\U000e0041", "\U000e007f"],
        }
        for klass, chars in cases.items():
            for char in chars:
                with self.subTest(klass=klass, cp=hex(ord(char))):
                    text = "ab" + char + "c"
                    result = hg.hidden_unicode(text)
                    self.assertFalse(result["clean"])
                    self.assertEqual(self.codes(result),
                                     [(klass, f"U+{ord(char):04X}", 2)])
                    self.assertNotIn("scrubbedText", result)

    def test_bom_is_advisory_only_at_index_zero(self):
        first = hg.hidden_unicode("\ufeffabc")
        self.assertTrue(first["clean"])
        self.assertEqual(self.codes(first), [("advisory", "U+FEFF", 0)])
        later = hg.hidden_unicode("a\ufeffbc")
        self.assertFalse(later["clean"])
        self.assertEqual(self.codes(later), [("zero-width", "U+FEFF", 1)])

    def test_rtl_and_emoji_texts_are_clean_with_advisory_findings(self):
        hebrew = "\u05e9\u05dc\u05d5\u05dd\u200f \u05e2\u05d5\u05dc\u05dd"
        persian = "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645 \u061c\u0633"
        emoji = "\U0001f468\u200d\U0001f469\u200d\U0001f467 ok"
        for text, count in ((hebrew, 1), (persian, 2), (emoji, 2)):
            with self.subTest(text=text):
                result = hg.hidden_unicode(text, return_text=True)
                self.assertTrue(result["clean"])
                self.assertEqual(len(result["findings"]), count)
                self.assertTrue(all(f["class"] == "advisory" for f in result["findings"]))
                self.assertEqual(result["scrubbedText"], text)

    def test_scrubbed_text_is_the_input_minus_reported_code_points(self):
        text = "a\u200bb\u202ec\U000e0041d\u200de\ufeff"
        result = hg.hidden_unicode(text, return_text=True)
        self.assertEqual(result["scrubbedText"], "abcd\u200de")
        self.assertEqual(result["scrubbedSha256"],
                         sha256("abcd\u200de".encode()).hexdigest())
        self.assertEqual(hg.hidden_unicode(text)["scrubbedSha256"], result["scrubbedSha256"])

    def test_empty_and_plain_text_are_clean(self):
        for text in ("", "plain ascii"):
            result = hg.hidden_unicode(text, return_text=True)
            self.assertTrue(result["clean"])
            self.assertEqual((result["findings"], result["truncated"]), ([], False))
            self.assertEqual(result["scrubbedText"], text)

    def test_findings_are_capped_but_the_scrub_is_complete(self):
        text = "\u200b" * (hg.MAX_FINDINGS + 10) + "x"
        result = hg.hidden_unicode(text, return_text=True)
        self.assertEqual(len(result["findings"]), hg.MAX_FINDINGS)
        self.assertTrue(result["truncated"])
        self.assertFalse(result["clean"])
        self.assertEqual(result["scrubbedText"], "x")

    def test_bound_is_one_mebibyte_of_utf8(self):
        self.assertTrue(hg.hidden_unicode("a" * hg.MAX_TEXT_BYTES)["clean"])
        over = hg.hidden_unicode("a" * hg.MAX_TEXT_BYTES + "a")
        self.assertEqual((over["outcome"], over["reason"]), ("refused", "input-too-large"))
        multibyte = hg.hidden_unicode("\u00e9" * (hg.MAX_TEXT_BYTES // 2 + 1))
        self.assertEqual(multibyte["reason"], "input-too-large")
        self.assertEqual(hg.hidden_unicode(b"x")["reason"], "invalid-input")
        for result in (over, multibyte):
            self.assertIs(result["executionAuthorization"], False)

    def test_findings_carry_no_text(self):
        result = hg.hidden_unicode("secret\u200b-sk-abcdefghijklmnop")
        self.assertEqual(set(result["findings"][0]), {"class", "codepoint", "index"})
        self.assertNotIn("secret", json.dumps(result))
        self.assertIs(result["executionAuthorization"], False)


FACTS = {
    "source": {"callers": "cli.main calls run()", "affected_api": "run(spec) signature",
               "user_instruction": "fix the crash"},
    "test": {"behavior_under_test": "run() rejects empty spec", "user_instruction": "add a test"},
    "config": {"reason": "pin the linter", "user_instruction": "tighten lint"},
    "docs": {"user_instruction": "document the flag"},
}
CLASS_PATHS = {"source": "agent_braid/core.py", "test": "tests/test_core.py",
               "config": "pyproject.toml", "docs": "docs/guide.md"}


def mutate(path, facts=None, tool="Edit"):
    event = {"tool": tool, "path": path}
    if facts is not None:
        event["facts"] = facts
    return event


class FactGateTests(Base):
    def test_target_class_by_path(self):
        for path, klass in (("tests/test_a.py", "test"), ("pkg/test_b.py", "test"),
                            ("tests/data/x.json", "test"), ("tests/conftest.py", "test"),
                            ("conftest.py", "config"), ("tox.ini", "config"),
                            (".github/workflows/ci.yml", "config"), ("README.md", "docs"),
                            ("a/b/notes.md", "docs"), ("docs/x.rst", "docs"),
                            ("agent_braid/core.py", "source"), ("scripts/tool.py", "source"),
                            ("docs/test_x.py", "test")):  # tests are checked before docs
            with self.subTest(path=path):
                self.assertEqual(hg.target_class(path), klass)

    def test_first_mutation_without_facts_is_denied_for_every_class_and_tool(self):
        for klass, path in CLASS_PATHS.items():
            for tool in hg.EDIT_TOOLS:
                with self.subTest(klass=klass, tool=tool):
                    record = hg.FactGate().decide(mutate(path, tool=tool))
                    self.assertRecord(record, "deny", "facts-required")
                    self.assertEqual(record["targetClass"], klass)
                    self.assertEqual(record["missing"], list(hg.REQUIRED_FACTS[klass]))

    def test_first_mutation_with_the_required_facts_is_allowed(self):
        for klass, path in CLASS_PATHS.items():
            with self.subTest(klass=klass):
                record = hg.FactGate().decide(mutate(path, FACTS[klass]))
                self.assertRecord(record, "allow", "ok")

    def test_each_missing_key_is_named_and_denies(self):
        required = {"source": ("callers", "affected_api", "user_instruction"),
                    "test": ("behavior_under_test", "user_instruction"),
                    "config": ("reason", "user_instruction"), "docs": ("user_instruction",)}
        self.assertEqual(hg.REQUIRED_FACTS, required)  # the contract's table, pinned
        for klass, path in CLASS_PATHS.items():
            for key in required[klass]:
                with self.subTest(klass=klass, key=key):
                    facts = {k: v for k, v in FACTS[klass].items() if k != key}
                    record = hg.FactGate().decide(mutate(path, facts))
                    self.assertRecord(record, "deny", "facts-required")
                    self.assertEqual(record["missing"], [key])

    def test_unsupported_facts_do_not_count(self):
        for bad in ("", "   \n", "x" * (hg.MAX_FACT_CHARS + 1), 7, None, ["a"]):
            with self.subTest(bad=bad):
                facts = {**FACTS["docs"], "user_instruction": bad}
                self.assertRecord(hg.FactGate().decide(mutate("a.md", facts)), "deny",
                                  "facts-required")
        edge = {"user_instruction": "x" * hg.MAX_FACT_CHARS}
        self.assertRecord(hg.FactGate().decide(mutate("a.md", edge)), "allow", "ok")
        for facts in ("text", ["user_instruction"], 3):
            self.assertRecord(hg.FactGate().decide(mutate("a.md", facts)), "deny",
                              "facts-required")

    def test_admitted_target_allows_later_mutations_without_facts(self):
        gate = hg.FactGate()
        self.assertRecord(gate.decide(mutate("agent_braid/core.py")), "deny", "facts-required")
        self.assertRecord(gate.decide(mutate("agent_braid/core.py", FACTS["source"])),
                          "allow", "ok")
        self.assertRecord(gate.decide(mutate("agent_braid/core.py")), "allow", "ok")
        self.assertRecord(gate.decide(mutate("./agent_braid/../agent_braid/core.py")),
                          "allow", "ok")
        self.assertRecord(gate.decide(mutate("agent_braid/other.py")), "deny", "facts-required")
        self.assertEqual(gate.admitted, 1)

    def test_a_denied_attempt_does_not_admit_the_target(self):
        gate = hg.FactGate()
        incomplete = {"callers": "x", "affected_api": "y"}
        self.assertRecord(gate.decide(mutate("a.py", incomplete)), "deny", "facts-required")
        self.assertRecord(gate.decide(mutate("a.py", incomplete)), "deny", "facts-required")
        self.assertEqual(gate.admitted, 0)

    def test_sessions_are_independent(self):
        first, second = hg.FactGate(), hg.FactGate()
        first.decide(mutate("a.py", FACTS["source"]))
        self.assertRecord(second.decide(mutate("a.py")), "deny", "facts-required")

    def test_target_budget(self):
        gate = hg.FactGate()
        for i in range(hg.MAX_TARGETS):
            self.assertEqual(gate.decide(mutate(f"m/f{i}.py", FACTS["source"]))["decision"],
                             "allow")
        over = gate.decide(mutate("m/last.py", FACTS["source"]))
        self.assertRecord(over, "deny", "target-budget-exceeded")
        for event in (mutate("m/f0.py", FACTS["source"]), mutate("m/f0.py"),
                      mutate("m/other.py")):
            self.assertRecord(gate.decide(event), "deny", "target-budget-exceeded")
        self.assertRecord(hg.FactGate().decide(mutate("m/last.py", FACTS["source"])),
                          "allow", "ok")

    def test_non_mutations_and_malformed_events(self):
        gate = hg.FactGate()
        for tool in ("Read", "Bash", "Grep"):
            self.assertRecord(gate.decide({"tool": tool, "path": "a.py"}), "allow",
                              "not-a-mutation")
        for event in (None, [], {}, {"tool": 3}, {"tool": "Edit"}, {"tool": "Edit", "path": 4},
                      {"tool": "Edit", "path": ""}):
            self.assertRecord(gate.decide(event), "deny", "invalid-event")
        for path in ("/etc/x", "../x.py"):
            self.assertRecord(gate.decide(mutate(path, FACTS["source"])), "deny", "path-escape")
        self.assertEqual(gate.admitted, 0)

    def test_records_do_not_echo_facts(self):
        gate = hg.FactGate()
        facts = {**FACTS["source"], "callers": "SECRET-CALLER-TEXT"}
        record = gate.decide(mutate("a.py", {k: v for k, v in facts.items()
                                             if k != "affected_api"}))
        self.assertNotIn("SECRET-CALLER-TEXT", json.dumps(record))
        self.assertRecord(gate.decide(mutate("b.py", facts | {"affected_api": "z"})), "allow",
                          "ok")

    def test_adapter_carries_gate_reasons(self):
        self.assertEqual(hg.to_hook_result(hg.FactGate().decide(mutate("a.py"))),
                         {"decision": "deny", "note": "facts-required"})


ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "tests" / "fixtures" / "spec092-gate-corpus.json"
EVIDENCE = ROOT / "specs" / "092-harness-integrity-guards" / "evidence"
TRIAL_FORMAT = "braid-spec092-gate-trial/v0.1"


def score_gate_corpus(corpus):
    """Scoring rule registered for T007 (H1): run each session on a fresh FactGate.

    An event is correct when its decision AND reason equal the label. Accuracy is
    ``correct/total``; H1 holds only if there is no miss. Misses are listed, never dropped.
    """
    total = correct = false_allow = false_deny = 0
    per_class, per_decision, misses = {}, {}, []
    for session in corpus["sessions"]:
        gate = hg.FactGate()
        for item in session["events"]:
            actual = gate.decide(item["event"])
            want = item["expected"]
            hit = (actual["decision"], actual["reason"]) == (want["decision"], want["reason"])
            total += 1
            correct += hit
            for table, key in ((per_class, item["targetClass"]), (per_decision, want["decision"])):
                row = table.setdefault(key, {"total": 0, "correct": 0})
                row["total"] += 1
                row["correct"] += hit
            if not hit:
                false_allow += want["decision"] == "deny" and actual["decision"] == "allow"
                false_deny += want["decision"] == "allow" and actual["decision"] == "deny"
                misses.append({"id": item["id"], "expected": want,
                               "actual": {"decision": actual["decision"],
                                          "reason": actual["reason"]}})
    return {"format": TRIAL_FORMAT, "total": total, "correct": correct,
            "accuracy": f"{correct}/{total}", "perClass": per_class,
            "perExpectedDecision": per_decision, "falseAllow": false_allow,
            "falseDeny": false_deny, "misses": misses, "h1Holds": not misses,
            "executionAuthorization": False}


class TrialCorpusTests(Base):
    def corpus(self):
        return json.loads(CORPUS.read_text(encoding="utf-8"))

    def test_corpus_is_synthetic_labelled_and_covers_the_four_classes(self):
        corpus = self.corpus()
        events = [e for s in corpus["sessions"] for e in s["events"]]
        self.assertTrue(corpus["synthetic"])
        self.assertGreaterEqual(len(events), 60)
        self.assertEqual({e["targetClass"] for e in events},
                         {"source", "test", "config", "docs"})
        self.assertEqual(len({e["id"] for e in events}), len(events))
        for item in events:
            self.assertIn(item["expected"]["decision"], ("allow", "deny"))
            self.assertEqual(item["targetClass"],
                             hg.target_class(hg._normalize(item["event"]["path"])))
            self.assertIs(item["expected"]["decision"] == "deny",
                          item["expected"]["reason"] == "facts-required")
        decisions = {e["expected"]["decision"] for e in events}
        self.assertEqual(decisions, {"allow", "deny"})

    def test_registration_binds_the_corpus_hash_and_scoring_rule(self):
        registration = json.loads((EVIDENCE / "t007-registration.json").read_text())
        self.assertEqual(registration["corpusSha256"],
                         sha256(CORPUS.read_bytes()).hexdigest())
        self.assertEqual(registration["eventCount"],
                         sum(len(s["events"]) for s in self.corpus()["sessions"]))
        self.assertIs(registration["executionAuthorization"], False)
        # The registration is frozen evidence: it names the scorer by its module path at
        # registration time, before the 2026-12-13 rename of harness_guards to
        # harness_integrity (see evidence/rename-20261213.json). The scorer itself is unchanged.
        self.assertEqual(registration["runner"], "tests.test_harness_guards.score_gate_corpus")

    def test_scoring_counts_a_planted_miss_instead_of_hiding_it(self):
        corpus = self.corpus()
        corpus["sessions"][0]["events"][0]["expected"] = {"decision": "allow", "reason": "ok"}
        result = score_gate_corpus(corpus)
        self.assertEqual(len(result["misses"]), 1)
        self.assertFalse(result["h1Holds"])
        self.assertEqual(result["falseDeny"], 1)
        self.assertEqual(result["correct"], result["total"] - 1)

    def test_recorded_trial_reproduces(self):
        path = EVIDENCE / "t007-trial.json"
        if not path.exists():
            self.skipTest("trial not yet run")
        recorded = json.loads(path.read_text())
        self.assertEqual(recorded["result"], score_gate_corpus(self.corpus()))
        self.assertEqual(recorded["corpusSha256"], sha256(CORPUS.read_bytes()).hexdigest())


def turn(text, turn_id="t1", active=False, report=False, evidence=False):
    return {"turn_id": turn_id, "text": text, "stop_hook_active": active,
            "require_report": report, "require_evidence": evidence}


COMPLETE = "Done.\n\nReport: fixed the crash.\nEvidence: see evidence/t001.json"


class StopCheckTests(Base):
    def check(self, value, state=None):
        return hg.stop_check(value, hg.StopState() if state is None else state)

    def test_trailing_question_outside_a_fence_is_denied(self):
        for text in ("All done. Should I continue?", "Done\n\nWhat next?\n\n  \n",
                     "Some text\nIs this ok?   ", "Q?\n```\ncode\n```\n",
                     "Q?\n~~~\ncode?\n~~~"):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text)), "deny", "chat-question")

    def test_question_inside_a_fence_or_mid_text_is_allowed(self):
        for text in ("Done.\n```\nwhy?\n```", "Done.\n```\nwhy?", "Why? Because.\nDone.",
                     "Is it ok? Yes, it is.",
                     "Done", "", "   \n\n", "~~~\nx?\n~~~\nDone."):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text)), "allow", "ok")

    def test_missing_report_is_denied_only_when_required(self):
        self.assertRecord(self.check(turn("Finished the work.", report=True)), "deny",
                          "missing-report")
        self.assertRecord(self.check(turn("Finished the work.")), "allow", "ok")
        for text in ("Report: done", "Report\ndone", "Intro\n## Report\ndone",
                     "## Report: done"):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text, report=True)), "allow", "ok")
        for text in ("The Report is below", "# Report\nx", "  Report: x",
                     "```\nReport: x\n```"):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text, report=True)), "deny",
                                  "missing-report")

    def test_missing_evidence_is_denied_only_when_required(self):
        self.assertRecord(self.check(turn("Report: done", evidence=True)), "deny",
                          "missing-evidence")
        self.assertRecord(self.check(turn("Report: done")), "allow", "ok")
        for text in ("see evidence/t005.json", "(specs/092/evidence/t005.json)",
                     "`evidence/x.md`"):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text, evidence=True)), "allow", "ok")
        for text in ("the evidence is good", "evidence/", "evidence and more"):
            with self.subTest(text=text):
                self.assertRecord(self.check(turn(text, evidence=True)), "deny",
                                  "missing-evidence")

    def test_complete_turn_is_allowed(self):
        self.assertRecord(self.check(turn(COMPLETE, report=True, evidence=True)), "allow", "ok")

    def test_checks_run_in_order_and_one_reason_is_given(self):
        both = turn("nothing\nReally?", report=True, evidence=True)
        self.assertRecord(self.check(both), "deny", "chat-question")
        no_q = turn("nothing", report=True, evidence=True)
        self.assertRecord(self.check(no_q), "deny", "missing-report")

    def test_at_most_one_deny_per_turn_id(self):
        state = hg.StopState()
        bad = turn("Really?", "t9")
        self.assertRecord(hg.stop_check(bad, state), "deny", "chat-question")
        self.assertTrue(state.has_denied("t9"))
        self.assertRecord(hg.stop_check(bad, state), "allow", "already-denied")
        self.assertRecord(hg.stop_check(turn("Again?", "t9"), state), "allow", "already-denied")
        self.assertRecord(hg.stop_check(turn("Other?", "t10"), state), "deny", "chat-question")
        self.assertEqual(state.size, 2)

    def test_allowed_turns_do_not_consume_the_deny(self):
        state = hg.StopState()
        self.assertRecord(hg.stop_check(turn("ok", "a"), state), "allow", "ok")
        self.assertFalse(state.has_denied("a"))
        self.assertRecord(hg.stop_check(turn("later?", "a"), state), "deny", "chat-question")

    def test_stop_hook_active_always_allows_and_records_nothing(self):
        state = hg.StopState()
        bad = turn("Really?", "t1", active=True, report=True, evidence=True)
        self.assertRecord(hg.stop_check(bad, state), "allow", "stop-hook-active")
        self.assertEqual(state.size, 0)
        self.assertRecord(hg.stop_check(turn("Really?", "t1"), state), "deny", "chat-question")

    def test_state_is_caller_held_and_independent(self):
        first, second = hg.StopState(), hg.StopState()
        hg.stop_check(turn("Really?"), first)
        self.assertRecord(hg.stop_check(turn("Really?"), second), "deny", "chat-question")

    def test_state_budget_allows_rather_than_loops(self):
        state = hg.StopState()
        for i in range(hg.MAX_TURNS):
            self.assertEqual(hg.stop_check(turn("q?", f"id{i}"), state)["decision"], "deny")
        self.assertRecord(hg.stop_check(turn("q?", "one-more"), state), "allow",
                          "state-budget-exceeded")

    def test_malformed_turns_fail_closed_without_recording(self):
        state = hg.StopState()
        good = turn("ok")
        for bad in (None, [], {}, {**good, "turn_id": ""}, {**good, "turn_id": 3},
                    {**good, "turn_id": "x" * (hg.MAX_TURN_ID + 1)}, {**good, "text": 3},
                    {**good, "stop_hook_active": "no"}, {**good, "require_report": 1},
                    {k: v for k, v in good.items() if k != "require_evidence"},
                    turn("a" * (hg.MAX_TEXT_BYTES + 1))):
            with self.subTest(bad=str(bad)[:60]):
                self.assertRecord(hg.stop_check(bad, state), "deny", "invalid-event")
        self.assertRecord(hg.stop_check(good, "not a state"), "deny", "invalid-event")
        self.assertEqual(state.size, 0)

    def test_adapter_and_no_echo(self):
        record = self.check(turn("secret-text-123?"))
        self.assertNotIn("secret-text-123", json.dumps(record))
        self.assertEqual(hg.to_hook_result(record),
                         {"decision": "deny", "note": "chat-question"})


class AdapterTests(Base):
    def test_adapter_returns_exactly_the_hook_result_shape(self):
        deny = hg.to_hook_result(hg.integrity_guard(edit("pyproject.toml")))
        allow = hg.to_hook_result(hg.integrity_guard(edit("a.py")))
        self.assertEqual(deny, {"decision": "deny", "note": "protected-config"})
        self.assertEqual(allow, {"decision": "allow", "note": "ok"})

    def test_adapter_fails_closed_on_a_bad_record(self):
        good = hg.integrity_guard(edit("a.py"))
        for record in (None, {}, {**good, "decision": "grant"}, {**good, "reason": ""},
                       {**good, "reason": "x" * 65}, {**good, "executionAuthorization": True},
                       {k: v for k, v in good.items() if k != "executionAuthorization"}):
            self.assertEqual(hg.to_hook_result(record),
                             {"decision": "deny", "note": "invalid-record"})

    def hookset(self):
        return compile_spec(make_spec(entries=[
            {"id": "g1-integrity", "events": ["PreToolUse"], "priority": 1,
             "onFailure": "deny"}]))

    def handler(self, _context, event):
        return hg.to_hook_result(hg.integrity_guard(dict(event["payload"])))

    def test_c6_hook_dispatch_accepts_the_adapter_result(self):
        events = [
            {"eventId": "e-0", "seq": 0, "event": "PreToolUse",
             "payload": {"tool": "Edit", "path": "pyproject.toml"}},
            {"eventId": "e-1", "seq": 1, "event": "PreToolUse",
             "payload": {"tool": "Edit", "path": "agent_braid/a.py"}},
            {"eventId": "e-2", "seq": 2, "event": "PreToolUse",
             "payload": {"tool": "Bash", "command": "git push -f"}},
        ]
        result = run(self.hookset(), events, {"g1-integrity": self.handler}).to_dict()
        rows = result["events"]
        self.assertEqual([r["decision"] for r in rows], ["deny", "allow", "deny"])
        self.assertEqual([r["hooks"][0]["status"] for r in rows], ["ok"] * 3)
        self.assertEqual(rows[0]["hooks"][0]["noteSha256"],
                         sha256(b"protected-config").hexdigest())
        self.assertIs(result["executionAuthorization"], False)
        self.assertIs(result["nativeExecution"], False)

    def test_hook_payload_bounds_still_apply_to_guard_events(self):
        big = {"eventId": "e-0", "seq": 0, "event": "PreToolUse",
               "payload": {"tool": "Bash", "command": "echo " + "x" * 3000}}
        row = run(self.hookset(), [big], {"g1-integrity": self.handler}).to_dict()["events"][0]
        self.assertEqual((row["status"], row["reason"]), ("rejected", "payload-budget-exceeded"))
        nested = {"eventId": "e-1", "seq": 0, "event": "PreToolUse",
                  "payload": {f"k{i}": "v" for i in range(hh.MAX_PAYLOAD_KEYS + 1)}}
        with self.assertRaises(hh.ProfileError):
            run(self.hookset(), [nested], {"g1-integrity": self.handler})

    def test_c6_admission_stays_blocked(self):
        self.assertEqual(derive_admission("C6", "E0"), ("blocked", "no-containment-qualification"))
        hookset = self.hookset()
        self.assertEqual(hookset.data["admission"],
                         {"state": "blocked", "blocker": "no-containment-qualification"})
        result = run(hookset, [], {}).to_dict()
        self.assertEqual(result["admission"]["state"], "blocked")
        self.assertIs(result["nativeExecution"], False)
        self.assertNotIn(result["admission"]["state"], ("implemented", "qualified", "enabled"))


class BoundaryTests(Base):
    def test_module_imports_only_the_standard_library(self):
        tree = ast.parse(MODULE.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names.add((node.module or "").split(".")[0])
        self.assertLessEqual(names, {"__future__", "hashlib", "posixpath", "re", "shlex",
                                     "typing"})
        self.assertFalse({"socket", "subprocess", "urllib", "os", "time"} & names)


if __name__ == "__main__":
    unittest.main()
