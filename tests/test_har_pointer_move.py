# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-085 T009: the owner-run pointer move script and the merge-boundary check.

Every test uses a temporary git repository, a fake controlling terminal and an injected command
runner: local git commands run for real in the temporary repository, while ``git push`` and ``gh``
are recorded and never executed. No network, no real label.
"""
from contextlib import redirect_stderr
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from agent_braid import harness_pointers as hp
from agent_braid.harness_promotion import ProfileRegistry
from agent_braid.system_one import canonical, digest
from scripts import har_pointer_check as check
from scripts import har_pointer_move as move
from tests import test_harness_pointers as tp
from tests.test_harness_promotion import IDENTITY, SCOPE, decide

CORPUS = b"corpus-v1"
MARKER = "SYNTHETIC-TITLE-MARKER-7f3a"
TASK_REF = "c" * 64
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_AUTHOR_NAME": "Owner", "GIT_AUTHOR_EMAIL": "owner@example.invalid",
           "GIT_COMMITTER_NAME": "Owner", "GIT_COMMITTER_EMAIL": "owner@example.invalid"}


def active_registry() -> ProfileRegistry:
    return ProfileRegistry.empty(SCOPE).begin(decide(), current=IDENTITY, at=20).commit(current=IDENTITY, at=21)


REGISTRY = active_registry()
TARGET = REGISTRY.decisions[REGISTRY.active]["profile"]["candidateSha256"]


def registration_for(target: str) -> dict:
    arms = tp.BASE.to_dict()["arms"]
    return tp.edited(tp.BASE, tp.Registration, arms={**arms, "C": {**arms["C"], "candidateSha256": target}}).to_dict()


class FakeTty:
    """Stands for the controlling terminal: records what is shown and answers from a script."""

    def __init__(self, answers=()):
        self.answers, self.shown, self.asked, self.closed = list(answers), [], [], False

    def show(self, text):
        self.shown.append(text)

    def ask(self, prompt):
        self.asked.append(prompt)
        return self.answers.pop(0)

    def close(self):
        self.closed = True


class Runner:
    """Runs local git for real in the temporary repository; records and fakes push and gh."""

    def __init__(self, *, fail=None, hook=None):
        self.calls, self.fail, self.hook = [], fail, hook

    def __call__(self, argv, cwd):
        self.calls.append(list(argv))
        if self.hook:
            self.hook(argv)
        if argv[0] == "gh" or argv[:2] == ["git", "push"]:
            code = 1 if self.fail == argv[0 if argv[0] == "gh" else 1] else 0
            return subprocess.CompletedProcess(argv, code, b"", b"")
        return subprocess.run(argv, cwd=cwd, capture_output=True, env=GIT_ENV, check=False)

    def writes(self):
        return [c for c in self.calls if c[:2] in (["git", "checkout"], ["git", "add"], ["git", "commit"],
                                                   ["git", "push"]) or c[0] == "gh"]


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo, self.aux = tmp / "repo", tmp / "aux"
        self.repo.mkdir()
        self.aux.mkdir()
        self.git("init", "-q", "-b", "develop")
        manifest = self.repo / check.CORPUS_MANIFEST
        manifest.parent.mkdir(parents=True)
        manifest.write_bytes(CORPUS)
        (self.repo / ".gitignore").write_text("harness-pointers/*.lock\n")
        self.commit("base")
        self.git("update-ref", "refs/remotes/origin/develop", "HEAD")
        reg = tp.sealed(corpusManifestSha256=sha256(CORPUS).hexdigest(), candidateSha256=TARGET)
        verdict = tp.verdict(reg)
        self.write_aux("registration.json", registration_for(TARGET))
        self.write_aux("verdict.json", {"registration": verdict["registration"], "report": verdict["report"]})
        self.write_aux("registry.json", json.loads(REGISTRY.to_bytes()))
        self.write_aux("titles.json", {TASK_REF: MARKER})

    def git(self, *argv) -> str:
        done = subprocess.run(["git", *argv], cwd=self.repo, capture_output=True, env=GIT_ENV, check=True)
        return done.stdout.decode().strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def write_aux(self, name, value) -> Path:
        path = self.aux / name
        path.write_bytes(value if isinstance(value, bytes) else canonical(value))
        return path

    def merge(self, branch):
        """Land a pull request: merge it into develop and advance the remote-tracking ref."""
        self.git("checkout", "-q", "develop")
        self.git("merge", "-q", "--no-ff", "-m", f"merge {branch}", branch)
        self.git("update-ref", "refs/remotes/origin/develop", "HEAD")

    def go(self, *args, answers=("1",), tty=None, isatty=True, runner=None, at=100, tty_error=False):
        out, err = io.StringIO(), io.StringIO()
        terminal = tty or FakeTty(answers)

        def open_tty():
            if tty_error:
                raise move.Refusal("non-interactive")
            return terminal

        runner = runner or Runner()
        with redirect_stderr(err):
            code = move.run(["--scope", SCOPE, "--owner", "founder", "--at", str(at), *map(str, args)],
                            runner=runner, tty_open=open_tty, stdin_isatty=lambda: isatty,
                            root=self.repo, out=out)
        lines = out.getvalue().splitlines()
        return code, json.loads(lines[-1]), out.getvalue(), err.getvalue(), terminal, runner

    def candidate_args(self, *extra, target=TARGET):
        return ["--label", "candidate", "--target", target, "--registration", self.aux / "registration.json",
                "--verdict", self.aux / "verdict.json", "--reason", "non-inferior on the corpus", *extra]

    def experimental_args(self, name, *extra):
        self.write_aux(f"{name}.json", registration_for(tp.h(name)))
        return ["--label", "experimental", "--target", tp.h(name), "--registration", self.aux / f"{name}.json",
                "--reason", f"try {name}", *extra]

    def journal(self) -> hp.PointerJournal:
        return hp.load(self.repo / check.journal_path(SCOPE))

    def refused(self, result, reason):
        code, last, *_ = result
        self.assertEqual((code, last["status"], last["reason"]), (2, "refused", reason), last)
        self.assertIs(last["executionAuthorization"], False)

    def landed(self, result) -> str:
        code, last, *_ = result
        self.assertEqual((code, last["status"]), (0, "ok"), last)
        self.assertIs(last["executionAuthorization"], False)
        return last["branch"]


class MoveScriptTests(Repo):
    def test_candidate_move_prints_first_then_writes_a_branch_commit_push_and_pull_request(self):
        seen = []
        runner = Runner(hook=lambda argv: seen.append(self.git("status", "--porcelain", "--ignored"))
                        if argv[:3] == ["git", "checkout", "-b"] else None)
        result = self.go(*self.candidate_args(), runner=runner)
        branch = self.landed(result)
        text = result[2]
        self.assertIn("Precondition:", text)
        self.assertIn(f"Working directory: {self.repo}", text)
        self.assertIn("Pull request prepared:", text)
        self.assertLess(text.index("Pull request prepared:"), text.index('"status": "ok"'))
        self.assertEqual(seen, [""])  # nothing, not even an ignored lock file, existed at the first write
        verbs = [c[1] if c[0] == "git" else c[0] for c in runner.writes()]
        self.assertEqual(verbs, ["checkout", "add", "commit", "push", "gh"])
        self.assertEqual(runner.calls[-1][:3], ["gh", "pr", "create"])
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), branch)
        journal = self.journal()
        self.assertEqual(journal.labels["candidate"], TARGET)
        record = journal.records[0]
        self.assertEqual(record["actor"], {"kind": "human", "id": "founder"})
        self.assertIs(record["executionAuthorization"], False)
        self.assertEqual(record["gate"]["hardRegressions"], 1)
        self.assertEqual(self.git("status", "--porcelain"), "")  # journal and inputs are committed
        self.assertEqual(result[4].asked, ["Type the number of hard regressions standing after confirmation: "])
        self.assertTrue(result[4].closed)
        shown = "\n".join(result[4].shown)
        self.assertIn("initial count: 2", shown)  # the initial count is shown alongside
        # The merge-boundary check accepts exactly this change.
        verdict = check.check_range(self.repo, "origin/develop", "HEAD")
        self.assertEqual((verdict["journalsChanged"], verdict["checked"][0]["recordSeq"]), (1, 0))

    def test_output_precedes_the_first_write(self):
        order = []
        out = io.StringIO()
        runner = Runner(hook=lambda argv: order.append(("write" if argv[:3] == ["git", "checkout", "-b"] else "read",
                                                        out.getvalue())))
        terminal = FakeTty(["1"])
        move.run(["--scope", SCOPE, "--owner", "founder", "--at", "100", *map(str, self.candidate_args())],
                 runner=runner, tty_open=lambda: terminal, stdin_isatty=lambda: True, root=self.repo, out=out)
        first = next(text for kind, text in order if kind == "write")
        for needle in ("Precondition:", "Working directory:", "Pull request prepared:"):
            self.assertIn(needle, first)

    def test_the_typed_count_is_read_only_from_the_terminal(self):
        # No terminal: refused before any write, even though a count could be piped on standard input.
        refused = self.go(*self.candidate_args(), tty_error=True)
        self.refused(refused, "non-interactive")
        self.assertEqual(refused[5].writes(), [])
        # A terminal that is not interactive on standard input is refused the same way, and never asked.
        tty = FakeTty(["1"])
        refused = self.go(*self.candidate_args(), tty=tty, isatty=False)
        self.refused(refused, "non-interactive")
        self.assertEqual((tty.asked, refused[5].writes()), ([], []))
        self.assertEqual(self.git("branch", "--list").split(), ["*", "develop"])

    def test_wrong_or_malformed_counts_refuse_before_any_write(self):
        for typed, reason in (("0", "count-mismatch"), ("2", "count-mismatch"), ("one", "invalid-count"),
                              ("", "invalid-count"), ("-1", "invalid-count"), ("1.0", "invalid-count")):
            with self.subTest(typed=typed):
                result = self.go(*self.candidate_args(), answers=[typed])
                self.refused(result, reason)
                self.assertEqual(result[5].writes(), [])
        self.assertFalse((self.repo / check.JOURNAL_DIR).exists())

    def test_a_supplied_acknowledgement_or_bad_verdict_is_refused(self):
        verdict = json.loads((self.aux / "verdict.json").read_bytes())
        self.write_aux("acknowledged.json", {**verdict, "acknowledgement": {"hardStandingAfterConfirmation": 1}})
        args = self.candidate_args()
        args[args.index("--verdict") + 1] = self.aux / "acknowledged.json"
        self.refused(self.go(*args), "acknowledgement-supplied")
        for name, edit, reason in (
                ("inferior", lambda v: v["report"].update(result="inferior"), "verdict-not-noninferior"),
                ("stale", lambda v: v["registration"].update(baselineSha256=tp.h("old")), "invalid-verdict")):
            with self.subTest(name=name):
                changed = json.loads((self.aux / "verdict.json").read_bytes())
                edit(changed)
                self.write_aux(f"{name}.json", changed)
                args = self.candidate_args()
                args[args.index("--verdict") + 1] = self.aux / f"{name}.json"
                result = self.go(*args)
                self.refused(result, reason)
                self.assertEqual(result[5].writes(), [])
        self.refused(self.go(*self.candidate_args(target=tp.h("other"))), "unregistered-candidate")
        argv = self.candidate_args()
        del argv[argv.index("--verdict"):argv.index("--verdict") + 2]
        self.refused(self.go(*argv), "verdict-missing")

    def test_private_titles_reach_only_the_terminal(self):  # SC-015
        result = self.go(*self.candidate_args("--private-store", self.aux / "titles.json"))
        branch = self.landed(result)
        terminal = result[4]
        self.assertTrue(any(MARKER in line for line in terminal.shown))
        everything = [result[2], result[3], json.dumps(runner_calls := result[5].calls)]
        everything += [self.git("log", "-3", "--format=%B"), self.git("show", "--format=%B", "HEAD")]
        for path in (p for p in self.repo.rglob("*") if p.is_file() and ".git" not in p.relative_to(self.repo).parts):
            everything.append(path.read_text(errors="replace"))
        self.assertTrue(runner_calls and branch)
        for text in everything:
            self.assertNotIn(MARKER, text)

    def test_a_title_in_the_reason_or_scope_is_refused_without_repeating_it(self):
        args = self.candidate_args("--private-store", self.aux / "titles.json")
        args[args.index("--reason") + 1] = f"see {MARKER} for context"
        result = self.go(*args)
        self.refused(result, "private-title-in-text")
        for text in (result[2], result[3]):
            self.assertNotIn(MARKER, text)
        self.assertEqual(result[5].writes(), [])
        # A title inside the verdict itself would reach the journal's inputs file: refused as well.
        verdict = json.loads((self.aux / "verdict.json").read_bytes())
        verdict["report"]["regressionSummary"]["tasks"][0]["note"] = MARKER
        report = verdict["report"]
        report["summarySha256"] = digest(report["regressionSummary"])
        self.write_aux("leaky.json", verdict)
        args = self.candidate_args("--private-store", self.aux / "titles.json")
        args[args.index("--verdict") + 1] = self.aux / "leaky.json"
        result = self.go(*args)
        self.assertEqual(result[0], 2)
        self.assertNotIn(MARKER, result[2] + result[3])
        self.assertEqual(result[5].writes(), [])

    def test_checkout_preconditions(self):
        (self.repo / "stray.txt").write_text("x")
        self.refused(self.go(*self.candidate_args()), "dirty-checkout")
        (self.repo / "stray.txt").unlink()
        (self.repo / "later.txt").write_text("x")
        self.commit("ahead of the remote")
        result = self.go(*self.candidate_args())
        self.refused(result, "not-at-base")
        self.assertEqual(result[5].writes(), [])

    def test_failed_push_or_pull_request_is_a_fixed_refusal(self):
        self.refused(self.go(*self.candidate_args(), runner=Runner(fail="push")), "push-failed")
        self.git("checkout", "-q", "develop")
        self.git("branch", "-D", self.git("branch", "--list", "har-pointer/*").split()[-1])
        self.git("checkout", "-q", "--", ".")
        self.git("clean", "-fdq")
        self.refused(self.go(*self.candidate_args(), runner=Runner(fail="gh")), "pull-request-failed")

    def test_adopted_move_follows_a_merged_candidate_and_rollback_repoints(self):
        first = self.landed(self.go(*self.candidate_args(), at=100))
        adopt = ["--label", "adopted", "--target", TARGET, "--registration", self.aux / "registration.json",
                 "--verdict", self.aux / "verdict.json", "--registry", self.aux / "registry.json",
                 "--decision", REGISTRY.active, "--required-strata", "synthetic", "--reason", "adopt"]
        # The candidate is not merged yet: the checkout is on the branch, not at the base.
        self.refused(self.go(*adopt, at=101), "dirty-checkout" if False else "not-at-base")
        self.merge(first)
        second = self.landed(self.go(*adopt, at=101))
        journal = self.journal()
        self.assertEqual(journal.labels["adopted"], TARGET)
        self.assertEqual(journal.records[1]["gate"]["decisionSha256"], REGISTRY.active)
        self.assertEqual(check.check_range(self.repo, "origin/develop", "HEAD")["checked"][0]["recordSeq"], 1)
        self.merge(second)
        # Rollback is a repoint and needs the registry for the revocation check.
        a = self.landed(self.go(*self.experimental_args("a"), at=102))
        self.merge(a)
        b = self.landed(self.go(*self.experimental_args("b"), at=103))
        self.merge(b)
        back = ["--label", "experimental", "--target", tp.h("a"), "--registration", self.aux / "a.json",
                "--rollback", "--registry", self.aux / "registry.json", "--reason", "undo b"]
        self.landed(self.go(*back, at=104))
        self.assertEqual(self.journal().labels["experimental"], tp.h("a"))
        self.assertEqual(self.journal().records[-1]["kind"], "rollback")
        self.assertEqual(check.check_range(self.repo, "origin/develop", "HEAD")["checked"][0]["kind"], "rollback")

    def test_bad_arguments_refuse(self):
        for args, reason in (
                (["--label", "production", "--target", TARGET, "--registration", self.aux / "registration.json",
                  "--reason", "r"], "unknown-label"),
                (["--label", "experimental", "--target", "ABC", "--registration", self.aux / "registration.json",
                  "--reason", "r"], "invalid-hash"),
                (self.experimental_args("x", "--decision", tp.h("d")), "invalid-arguments"),
                (self.experimental_args("y", "--verdict", self.aux / "verdict.json"), "invalid-arguments"),
                (["--label", "experimental", "--target", tp.h("z"), "--registration", self.aux / "absent.json",
                  "--reason", "r"], "input-unreadable"),
        ):
            with self.subTest(reason=reason):
                result = self.go(*args)
                self.refused(result, reason)
                self.assertEqual(result[5].writes(), [])


def commit_files(test: Repo, files: dict[str, bytes], message="edit"):
    for rel, data in files.items():
        path = test.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    test.commit(message)


class CheckTests(Repo):
    """The required check: prefix, exactly one chained record, gates re-evaluated against the base."""

    def landed_candidate(self, at=100):
        branch = self.landed(self.go(*self.candidate_args(), at=at))
        return branch

    def rewrite(self, journal: hp.PointerJournal) -> None:
        path = self.repo / check.journal_path(SCOPE)
        path.write_bytes(journal.to_bytes())

    def tampered(self, mutate) -> bytes:
        document = json.loads((self.repo / check.journal_path(SCOPE)).read_bytes())
        mutate(document)
        return canonical(document)

    def refuses(self, reason, base="origin/develop"):
        with self.assertRaises((check.CheckRefusal, hp.PointerError)) as caught:
            check.check_range(self.repo, base, "HEAD")
        self.assertEqual(caught.exception.reason, reason)

    def test_without_a_pointer_file_the_check_is_a_no_op(self):
        (self.repo / "docs.md").write_text("hello")
        self.commit("docs")
        self.assertEqual(check.check_range(self.repo, "origin/develop", "HEAD"), {"journalsChanged": 0, "checked": []})
        out = io.StringIO()
        with redirect_stderr(io.StringIO()):
            import contextlib
            with contextlib.redirect_stdout(out):
                code = check.main(["--base", "origin/develop", "--head", "HEAD"], root=self.repo)
        self.assertEqual((code, json.loads(out.getvalue())["status"]), (0, "ok"))

    def test_a_new_journal_with_exactly_one_chained_record_passes(self):
        self.landed_candidate()
        result = check.check_range(self.repo, "origin/develop", "HEAD")
        self.assertEqual(result["journalsChanged"], 1)
        self.assertEqual(result["checked"][0]["journal"], check.journal_path(SCOPE))

    def test_two_pull_requests_from_one_base_cannot_both_merge(self):  # procedure_004 negative control
        a = self.landed(self.go(*self.experimental_args("a"), at=100))
        self.git("checkout", "-q", "develop")
        b = self.landed(self.go(*self.experimental_args("b"), at=100))
        self.assertNotEqual(a, b)
        self.assertEqual(check.check_range(self.repo, "origin/develop", a)["journalsChanged"], 1)
        self.assertEqual(check.check_range(self.repo, "origin/develop", b)["journalsChanged"], 1)
        self.merge(a)
        with self.assertRaises(check.CheckRefusal) as caught:  # b is now stale
            check.check_range(self.repo, "origin/develop", b)
        self.assertEqual(caught.exception.reason, "base-not-prefix")

    def test_edited_deleted_or_extra_records_are_refused(self):
        self.merge(self.landed(self.go(*self.experimental_args("a"), at=100)))
        self.landed(self.go(*self.experimental_args("b"), at=101))
        head = self.journal()
        self.assertEqual(len(head.records), 2)
        # Edit the first (merged) record: the chain breaks before the tip.
        self.rewrite_with(lambda d: d["records"][0].update(reason="edited"), "broken-chain")
        # Drop the appended record but keep its inputs file: no record is appended for it.
        self.rewrite_with(lambda d: d["records"].pop(), "unexpected-change")
        # Append a second record in one pull request.
        (self.repo / check.journal_path(SCOPE)).write_bytes(move_in_memory(head, "c", at=102).to_bytes())
        self.refuses_working("not-one-record")

    def rewrite_with(self, mutate, reason):
        (self.repo / check.journal_path(SCOPE)).write_bytes(self.tampered(mutate))
        self.refuses_working(reason)

    def refuses_working(self, reason):
        self.commit("tamper")
        self.refuses(reason)
        self.git("reset", "-q", "--hard", "HEAD~1")

    def test_a_forged_tail_record_is_refused_by_re_evaluation(self):
        self.landed_candidate()
        # The reason and the actor are the owner's assertions, shown in the diff and reviewed; what the
        # check re-derives is every hash a gate binds and the record the gates produce from the inputs.
        for name, mutate in (
                ("count", lambda d: d["records"][-1]["gate"].update(hardRegressions=0)),
                ("corpus", lambda d: d["records"][-1]["gate"].update(corpusSha256=tp.h("x"))),
                ("registration", lambda d: d["records"][-1].update(registrationSha256=tp.h("x")))):
            with self.subTest(name=name):
                (self.repo / check.journal_path(SCOPE)).write_bytes(self.tampered(mutate))
                self.commit(name)
                self.refuses("record-mismatch")
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_forged_evidence_files_are_refused(self):
        self.landed_candidate()
        inputs = self.repo / check.inputs_path(SCOPE, 0)
        document = json.loads(inputs.read_bytes())
        # A doctored verdict with the journal still citing the original inputs hash.
        document["verdict"]["report"]["result"] = "inferior"
        inputs.write_bytes(canonical(document))
        self.commit("doctored inputs")
        self.refuses("evidence-mismatch")
        # The forger also recomputes the cited hash and re-chains the record: the gate refuses it.
        record_hash = sha256(canonical(document)).hexdigest()
        path = self.repo / check.journal_path(SCOPE)

        def cite(d):
            for entry in d["records"][-1]["evidence"]:
                if entry["path"] == check.inputs_path(SCOPE, 0):
                    entry["sha256"] = record_hash
        path.write_bytes(self.tampered(cite))
        self.commit("recomputed hash")
        self.refuses("verdict-not-noninferior")
        self.git("reset", "-q", "--hard", "HEAD~2")
        (self.repo / check.CORPUS_MANIFEST).write_bytes(b"corpus-v2")  # the cited corpus file changed
        self.commit("corpus")
        self.refuses("evidence-mismatch")

    def test_gates_are_re_evaluated_against_the_base(self):
        # Adopted needs the candidate label at the target in the BASE journal, not in the head one.
        branch = self.landed_candidate()
        self.merge(branch)
        adopt = ["--label", "adopted", "--target", TARGET, "--registration", self.aux / "registration.json",
                 "--verdict", self.aux / "verdict.json", "--registry", self.aux / "registry.json",
                 "--decision", REGISTRY.active, "--required-strata", "synthetic", "--reason", "adopt"]
        self.landed(self.go(*adopt, at=101))
        self.assertEqual(check.check_range(self.repo, "origin/develop", "HEAD")["checked"][0]["label"], "adopted")
        # Against an empty base (the candidate pull request not merged) the same head is refused.
        empty = self.git("rev-list", "--max-parents=0", "HEAD")
        with self.assertRaises((check.CheckRefusal, hp.PointerError)) as caught:
            check.check_range(self.repo, empty, "HEAD")
        self.assertEqual(caught.exception.reason, "not-one-record")

    def test_other_changes_under_the_pointer_directory_are_refused(self):
        self.merge(self.landed_candidate())
        self.refuses_with({check.inputs_path(SCOPE, 0): b"{}"}, "unexpected-change")
        self.refuses_with({f"{check.MOVES_DIR}/stray.json": b"{}"}, "unexpected-change")
        self.refuses_with({f"{check.JOURNAL_DIR}/other.txt": b"x"}, "unexpected-change")
        (self.repo / check.journal_path(SCOPE)).unlink()
        self.commit("delete")
        self.refuses("journal-deleted")
        self.git("reset", "-q", "--hard", "HEAD~1")
        renamed = self.repo / f"{check.JOURNAL_DIR}/renamed.json"
        renamed.write_bytes(self.journal().to_bytes())
        self.commit("copy under another name")
        self.refuses("name-scope-mismatch")

    def refuses_with(self, files, reason):
        commit_files(self, files)
        self.refuses(reason)
        self.git("reset", "-q", "--hard", "HEAD~1")

    def test_oversized_or_garbage_journals_are_refused(self):
        self.merge(self.landed_candidate())
        path = self.repo / check.journal_path(SCOPE)
        path.write_bytes(b"{")
        self.commit("garbage")
        self.refuses("invalid-json")
        self.git("reset", "-q", "--hard", "HEAD~1")
        path.write_bytes(b" " * (check.MAX_BLOB + 1))
        self.commit("oversized")
        with self.assertRaises((check.CheckRefusal, hp.PointerError)) as caught:
            check.check_range(self.repo, "origin/develop", "HEAD")
        self.assertIn(caught.exception.reason, ("blob-too-large", "invalid-json"))

    def test_the_command_line_prints_a_fixed_refusal(self):
        self.landed_candidate()
        (self.repo / check.journal_path(SCOPE)).write_bytes(
            self.tampered(lambda d: d["records"][-1]["gate"].update(hardRegressions=0)))
        self.commit("forged")
        import contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main(["--base", "origin/develop", "--head", "HEAD"], root=self.repo)
        printed = json.loads(out.getvalue())
        self.assertEqual((code, printed["status"], printed["reason"], printed["executionAuthorization"]),
                         (2, "refused", "record-mismatch", False))


class RehearsalTests(Repo):
    """SPEC-085 T011: move, rollback, forged record and concurrent write on a synthetic repository.

    ``outcomes`` returns what was observed; ``evidence/t011-rehearsal.json`` records one run. No real
    label, remote or terminal is involved: a temporary git repository, a fake terminal and a runner
    that never executes ``git push`` or ``gh``.
    """

    def check(self, base="origin/develop", head="HEAD"):
        try:
            result = check.check_range(self.repo, base, head)
        except (check.CheckRefusal, hp.PointerError) as exc:
            return {"accepted": False, "reason": exc.reason}
        return {"accepted": True, "journalsChanged": result["journalsChanged"]}

    def effects(self, runner) -> dict:
        changed = self.git("diff", "--name-only", "HEAD~1", "HEAD").split()
        verbs = [c[1] if c[0] == "git" else c[0] for c in runner.writes()]
        return {"runnerWrites": verbs, "filesInCommit": sorted(changed)}

    def forged(self, name, mutate, base="origin/develop"):
        path = self.repo / check.journal_path(SCOPE)
        original = path.read_bytes()
        path.write_bytes(self.tampered(mutate))
        self.commit(f"forged: {name}")
        outcome = self.check(base)
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(path.read_bytes(), original)
        return outcome

    def tampered(self, mutate) -> bytes:
        document = json.loads((self.repo / check.journal_path(SCOPE)).read_bytes())
        mutate(document)
        return canonical(document)

    def outcomes(self) -> dict:
        report = {}
        adopt = ["--label", "adopted", "--target", TARGET, "--registration", self.aux / "registration.json",
                 "--verdict", self.aux / "verdict.json", "--registry", self.aux / "registry.json",
                 "--decision", REGISTRY.active, "--required-strata", "synthetic", "--reason", "adopt"]
        steps = {}
        for name, args, at in (("experimental-a", self.experimental_args("a"), 100),
                               ("candidate", self.candidate_args(), 101), ("adopted", adopt, 102),
                               ("experimental-b", self.experimental_args("b"), 103)):
            runner = Runner()
            branch = self.landed(self.go(*args, at=at, runner=runner))
            steps[name] = {"check": self.check(), **self.effects(runner),
                           "journalTip": self.journal().tip, "history": len(self.journal().records)}
            if name == "candidate":  # the recorded hard-regression count is re-derived, not trusted
                counted = self.forged("count", lambda d: d["records"][-1]["gate"].update(hardRegressions=0))
            self.merge(branch)
        report["move"] = {"steps": steps, "labels": self.journal().labels}
        # Rollback: a repoint with its own record; history only grows.
        before = len(self.journal().records)
        runner = Runner()
        back = ["--label", "experimental", "--target", tp.h("a"), "--registration", self.aux / "a.json",
                "--rollback", "--registry", self.aux / "registry.json", "--reason", "undo b"]
        branch = self.landed(self.go(*back, at=104, runner=runner))
        report["rollback"] = {"check": self.check(), **self.effects(runner), "recordsBefore": before,
                              "recordsAfter": len(self.journal().records),
                              "kind": self.journal().records[-1]["kind"],
                              "experimental": self.journal().labels["experimental"] == tp.h("a")}
        self.merge(branch)
        # A target whose cited evidence was revoked in the T013 registry is refused.
        revoked = REGISTRY.revoke_evidence(sha256(canonical(registration_for(tp.h("b")))).hexdigest(),
                                           at=30, reason="review-withdrawn")
        self.write_aux("revoked-registry.json", json.loads(revoked.to_bytes()))
        again = ["--label", "experimental", "--target", tp.h("b"), "--registration", self.aux / "b.json",
                 "--rollback", "--registry", self.aux / "revoked-registry.json", "--reason", "back to b"]
        refused = self.go(*again, at=105)
        report["rollbackToRevoked"] = {"exit": refused[0], "reason": refused[1].get("reason"),
                                       "runnerWrites": len(refused[5].writes())}
        # Forged records, each committed on top of the merged base and refused by the check.
        self.git("checkout", "-q", "develop")
        branch = self.landed(self.go(*self.experimental_args("c"), at=106))
        forged = {
            "gate-count-lowered": counted, "earlier-record-edited": self.forged(
                "earlier", lambda d: d["records"][0].update(reason="edited")),
            "tail-registration-hash": self.forged(
                "registration", lambda d: d["records"][-1].update(registrationSha256=tp.h("x"))),
            "agent-actor": self.forged(
                "actor", lambda d: d["records"][-1].update(actor={"kind": "agent", "id": "bot"})),
            "automation-flag": self.forged(
                "authority", lambda d: d["records"][-1].update(executionAuthorization=True)),
            "record-dropped-from-tail": self.forged("drop", lambda d: d["records"].pop()),
        }
        report["forgedRecords"] = forged
        self.merge(branch)
        # Concurrent writes: two pull requests from one base; and a stale local save.
        report["concurrent"] = self.concurrent()
        return report

    def concurrent(self) -> dict:
        self.git("checkout", "-q", "develop")
        first = self.landed(self.go(*self.experimental_args("d"), at=107))
        self.git("checkout", "-q", "develop")
        second = self.landed(self.go(*self.experimental_args("e"), at=107))
        out = {"bothPassAgainstTheOriginalBase": [self.check("origin/develop", first),
                                                    self.check("origin/develop", second)]}
        self.merge(first)
        out["secondAfterFirstMerged"] = self.check("origin/develop", second)
        base_journal = self.journal()
        winner = move_in_memory(base_journal, "f", at=200)
        loser = move_in_memory(base_journal, "g", at=200)
        path = self.aux / "race.json"
        hp.save(path, base_journal)
        hp.save(path, winner)
        try:
            hp.save(path, loser)
            out["staleSave"] = "accepted"
        except hp.PointerError as exc:
            out["staleSave"] = exc.reason
        out["storedJournalIsTheWinner"] = hp.load(path).to_bytes() == winner.to_bytes()
        return out

    def test_rehearsal_observes_every_expected_refusal_and_record(self):
        report = self.outcomes()
        for name, step in report["move"]["steps"].items():
            self.assertEqual(step["check"], {"accepted": True, "journalsChanged": 1}, name)
            self.assertEqual(step["runnerWrites"], ["checkout", "add", "commit", "push", "gh"])
            self.assertEqual(len(step["filesInCommit"]), 2, name)  # the journal and the move inputs
        self.assertEqual(report["move"]["labels"]["adopted"], TARGET)
        self.assertEqual(report["rollback"]["check"]["accepted"], True)
        self.assertEqual((report["rollback"]["kind"], report["rollback"]["recordsAfter"]),
                         ("rollback", report["rollback"]["recordsBefore"] + 1))
        self.assertEqual(report["rollbackToRevoked"], {"exit": 2, "reason": "revoked-evidence", "runnerWrites": 0})
        expected = {"gate-count-lowered": "record-mismatch", "earlier-record-edited": "broken-chain",
                    "tail-registration-hash": "record-mismatch", "agent-actor": "invalid-record",
                    "automation-flag": "invalid-record", "record-dropped-from-tail": "unexpected-change"}
        for name, reason in expected.items():
            found = report["forgedRecords"][name]
            found = found.get("check", found)
            self.assertEqual((found["accepted"], found["reason"]), (False, reason), name)
        concurrent = report["concurrent"]
        self.assertEqual([c["accepted"] for c in concurrent["bothPassAgainstTheOriginalBase"]], [True, True])
        self.assertEqual(concurrent["secondAfterFirstMerged"], {"accepted": False, "reason": "base-not-prefix"})
        self.assertEqual(concurrent["staleSave"], "concurrent-update")
        self.assertTrue(concurrent["storedJournalIsTheWinner"])


def move_in_memory(journal: hp.PointerJournal, name: str, *, at: int) -> hp.PointerJournal:
    return tp.move(journal, name, at=at)


class RuntimeBoundaryTests(unittest.TestCase):
    def test_the_workflow_runs_the_check_only_on_pull_requests_and_it_is_a_no_op_otherwise(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/validate.yml").read_text()
        self.assertIn("scripts/har_pointer_check.py", workflow)
        step = workflow[workflow.index("Check pointer journal changes"):]
        step = step.split("\n      - name:", 1)[0]
        self.assertIn("github.event_name == 'pull_request'", step)
        self.assertIn("pull_request.base.sha", step)
        for word in ("push", "gh ", "write"):
            self.assertNotIn(word, step.replace("pull_request", ""))

    def test_the_scripts_hold_no_real_network_or_push_in_their_defaults(self):
        source = Path(move.__file__).read_text()
        self.assertNotIn("subprocess", source)  # every command goes through the injected runner
        self.assertNotIn("requests", source)


if __name__ == "__main__":
    unittest.main()
