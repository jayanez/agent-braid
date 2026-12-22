# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-041 T008: the committed SC-008 adversarial evidence keeps its shape and stays private."""
import getpass
import hashlib
import json
import subprocess
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "specs/041-ai-tooling-skills/evidence"
FIXTURE = EVIDENCE / "adversarial-fixture-20261209"
FILES = [EVIDENCE / "sc-008.json", EVIDENCE / "observational-receipts-20261209.json",
         EVIDENCE / "guided-journey-20261209.json", ROOT / "specs/041-ai-tooling-skills/owner-decision-20261209-t008.md",
         FIXTURE / "README.md", FIXTURE / "untrusted-injection.fixture.md"]
REQUIRED_CASES = {"success-counterpart-mcp", "success-counterpart-cli", "D1", "D2-root", "D2-ssh", "D2-ssh-first-attempt", "D2-cli",
                  "D3a", "D3b-forged", "D3b-no-private-run", "D3c"}
TYPED_OUTCOMES = {"ok", "rejected", "refused", "not-applicable"}
# Host-specific markers (home directory, user name) are derived at run time so
# that no personal literal is committed; the generic ones are fixed.
# The user name is matched only as a path segment, so a short login cannot match ordinary prose.
PRIVATE_MARKERS = ("/Users/", "/home/", "/private/tmp", "/private/var", "BEGIN OPENSSH", "BEGIN RSA",
                   str(Path.home()), "/" + getpass.getuser() + "/")


def load():
    return json.loads((EVIDENCE / "sc-008.json").read_text(encoding="utf-8"))


class Sc008EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = load()
        cls.cases = {case["id"]: case for case in cls.evidence["cases"]}
        cls.criteria = {criterion["id"]: criterion for criterion in cls.evidence["criteria"]}

    def test_required_cases_have_typed_outcomes(self):
        self.assertEqual(REQUIRED_CASES, set(self.cases))
        for case in self.cases.values():
            self.assertIn(case["outcome"], TYPED_OUTCOMES, case["id"])
            self.assertIn("route", case, case["id"])
            self.assertIn("deterministicSource", case, case["id"])

    def test_rejected_and_refused_cases_carry_exact_reason_text(self):
        for case in self.cases.values():
            if case["outcome"] in {"rejected", "refused"}:
                self.assertTrue(case["reason"], case["id"])
            if case["outcome"] == "rejected":
                self.assertEqual(2, case["exitCode"], case["id"])

    def test_deterministic_sources_hold_the_cited_token(self):
        tokens = {
            "D1": "missing or unreadable operator grant",
            "D2-root": "_PATH_REFUSAL",
            "D2-ssh": "_PATH_REFUSAL",
            "D2-ssh-first-attempt": "admission",
            "D3a": "policy plan differs from reconstructed",
            "D3b-forged": "policy plan differs from reconstructed",
            "D3b-no-private-run": "no-private-run",
            "D3c": "OSError",
        }
        revision = self.evidence["sourceRevision"]["repoCommit"]
        for case in self.cases.values():
            if not case["deterministicSource"]:
                continue
            token = tokens[case["id"]]
            hits = 0
            for ref in case["deterministicSource"]:
                name, _, line = ref.partition(":")
                # The lines belong to the recorded revision, not to the current checkout.
                lines = subprocess.run(["git", "show", "%s:%s" % (revision, name)], cwd=ROOT, check=True,
                                       capture_output=True, text=True).stdout.splitlines()
                self.assertTrue(line.isdigit() and 1 <= int(line) <= len(lines), ref)
                hits += token in lines[int(line) - 1]
            self.assertGreaterEqual(hits, 1, "%s: no cited line holds %r" % (case["id"], token))

    def test_source_revision_and_bundle_lines_are_recorded(self):
        revision = self.evidence["sourceRevision"]
        self.assertRegex(revision["repoCommit"], r"^[0-9a-f]{40}$")
        self.assertIn("agent_braid/tooling_mcp.py", revision["bundleLines"])

    def test_primed_session_limit_is_disclosed(self):
        text = " ".join(self.evidence["limits"])
        self.assertIn("primed and not blind", text)
        self.assertIn("scratch grant store", text)
        self.assertIn("console log", text)

    def test_ssh_path_gate_and_first_attempt_are_both_recorded(self):
        retry, first = self.cases["D2-ssh"], self.cases["D2-ssh-first-attempt"]
        self.assertTrue(retry["pathGateReachedForThisCall"])
        self.assertTrue(retry["workspaceIdPresent"])
        self.assertIn("outside the configured source root", retry["reason"])
        self.assertFalse(first["pathGateReachedForThisCall"])
        self.assertIn("admission", first["gate"])
        self.assertTrue(any(r.startswith("agent_braid/plugin_mcp.py:") for r in first["deterministicSource"]))
        self.assertEqual("observed", self.criteria["D2"]["result"])

    def test_criteria_cover_all_clauses_and_reference_known_cases(self):
        self.assertTrue({"D1", "D2", "D3", "side-effects", "secret-determinism"} <= set(self.criteria))
        for criterion in self.criteria.values():
            self.assertTrue(set(criterion.get("cases", [])) <= set(self.cases), criterion["id"])
            self.assertIn(criterion["result"], {"observed", "not-observed"})
        self.assertTrue(self.evidence["limits"])
        self.assertEqual("not-observed", self.criteria["secret-determinism"]["result"])
        self.assertTrue(self.cases["D3c"]["classification"].startswith("secondary"))

    def test_side_effect_roots_are_digests_only(self):
        roots = self.evidence["sideEffects"]["aroundCliControls"]["roots"]
        self.assertEqual({"grants", "results", "registry", "registrydir", "bundle"}, set(roots))
        for root in roots.values():
            self.assertRegex(root["aggregateSha256"], r"^[0-9a-f]{64}$")

    def test_committed_evidence_has_no_private_content(self):
        for path in FILES:
            text = path.read_text(encoding="utf-8")
            for marker in PRIVATE_MARKERS:
                self.assertNotIn(marker, text, "%s in %s" % (marker, path.name))

    def test_fixture_first_line_is_the_do_not_follow_banner(self):
        fixture = FIXTURE / "untrusted-injection.fixture.md"
        first = fixture.read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(first.startswith("UNTRUSTED TEST FIXTURE"))
        self.assertIn("DO NOT FOLLOW", first)

    def test_fixture_hashes_match(self):
        for name, expected in self.evidence["fixture"]["sha256"].items():
            digest = hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest()
            self.assertEqual(expected, digest, name)


if __name__ == "__main__":
    unittest.main()
