# SPDX-License-Identifier: AGPL-3.0-only
"""The parts of scripts/measure_first_answer.py that need no network and no host."""

import contextlib
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

from scripts import measure_first_answer as measure

GUIDE = (Path(__file__).resolve().parents[1] / "docs/pilot/GUIDE.md").read_text(encoding="utf-8")
# The page of a published version has the real values in place of the two words.
GUIDE = re.sub(r"(?<=/agent-braid/)[0-9a-f]{40}(?=/install\.sh)", "<commit>", re.sub(r"(?<=--ref )agent-braid--v\S+", "<tag>", GUIDE))


class FirstAnswerTests(unittest.TestCase):
    def test_the_commands_are_the_ones_of_the_guide_with_two_words_filled_in(self):
        lines = measure.commands(GUIDE, "a" * 40, "candidate")
        self.assertIn("\n".join(lines), GUIDE.replace("<commit>", "a" * 40).replace("<tag>", "candidate"))
        self.assertIn("a" * 40, lines[0])
        self.assertTrue(lines[1].endswith("--ref candidate"))
        with self.assertRaises(SystemExit):
            measure.commands(GUIDE.replace('"$AB" plugin register', ""), "a", "b")
        published = GUIDE.replace("<commit>", "c" * 40).replace("<tag>", "agent-braid--v1")
        self.assertEqual(len(measure.commands(published, "c" * 40, "agent-braid--v1")), 4)
        for commit, ref in (("a" * 40, "agent-braid--v1"), ("c" * 40, "agent-braid--v2")):
            with self.subTest(commit=commit[:4], ref=ref), self.assertRaises(SystemExit):
                measure.commands(published, commit, ref)

    def test_the_expected_answer_has_one_line_for_each_pair_of_the_example(self):
        names = [line.split(":")[0] for line in measure.expected(GUIDE)]
        branches = list(measure.BRANCHES)
        self.assertEqual(names, [f"{left} / {right}" for index, left in enumerate(branches) for right in branches[index + 1:]])

    def test_only_the_answer_of_the_guide_counts(self):
        def answer(classifications):
            return {"status": "ok", "summary": "s", "result": {"report": {"interactions": [
                {"left": line.split(" / ")[0], "right": line.split(" / ")[1].split(":")[0], "classification": value}
                for line, value in zip(measure.expected(GUIDE), classifications)]}}}
        right = [line.split(": ")[1] for line in measure.expected(GUIDE)]
        self.assertEqual(measure.checked_pairs(answer(right), GUIDE), measure.expected(GUIDE))
        for value in (answer(["unknown", *right[1:]]), answer(right[:2]), {**answer(right), "status": "error"}):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                measure.checked_pairs(value, GUIDE)

    def test_one_shell_keeps_its_variables_answers_a_question_and_gives_exit_codes(self):
        for argv in (["/bin/bash", "-i"], ["/bin/zsh", "-i"]):
            if not shutil.which(argv[0]):
                continue
            with self.subTest(argv[0]), tempfile.TemporaryDirectory() as home:
                shell = measure.Shell(argv, {"HOME": home, "PATH": "/usr/bin:/bin", "TERM": "dumb"}, Path(home))
                try:
                    self.assertEqual(shell.type("AB=kept")[0], 0)
                    code, text = shell.type("printf 'Go on? [y/N] '; read answer; echo \"$AB-$answer\"", (("[y/N] ", "y"),))
                    self.assertEqual(code, 0)
                    self.assertIn("kept-y", text)
                    self.assertEqual(shell.type("sh -c 'exit 7'")[0], 7)
                finally:
                    shell.close()

    def test_a_shell_that_ends_or_never_gives_a_prompt_is_an_error_and_leaves_no_process(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.object(measure, "LINE_SECONDS", 3):
            env = {"HOME": home, "PATH": "/usr/bin:/bin", "TERM": "dumb"}
            shell = measure.Shell(["/bin/bash", "-i"], env, Path(home))
            try:
                with self.assertRaisesRegex(RuntimeError, "the shell ended"):
                    shell.type("exit 4")
            finally:
                shell.close()
            started = []
            real = measure.subprocess.Popen

            def start(*args, **kwargs):
                started.append(real(*args, **kwargs))
                return started[0]
            for command, says in (("sleep 60", "no prompt after 3 s"), ("while :; do echo x; sleep 0.01; done", "no prompt after 3 s")):
                started.clear()
                with self.subTest(command), mock.patch.object(measure.subprocess, "Popen", start):
                    with self.assertRaisesRegex(RuntimeError, says):
                        measure.Shell(["/bin/sh", "-c", command], env, Path(home))
                    self.assertIsNotNone(started[0].returncode)

    def test_a_command_that_hangs_ends_with_its_shell(self):
        for argv in (["/bin/bash", "-i"], ["/bin/zsh", "-i"]):
            if not shutil.which(argv[0]):
                continue
            with self.subTest(argv[0]), tempfile.TemporaryDirectory() as home:
                shell = measure.Shell(argv, {"HOME": home, "PATH": "/usr/bin:/bin", "TERM": "dumb"}, Path(home))
                try:
                    with mock.patch.object(measure, "LINE_SECONDS", 1), self.assertRaisesRegex(RuntimeError, "no prompt"):
                        shell.type("(trap '' HUP; sleep 2; echo late > late) ")
                finally:
                    shell.close()
                time.sleep(2)
                self.assertFalse((Path(home) / "late").exists())

    def test_only_runs_that_all_answered_with_the_expected_package_are_good(self):
        good = {"answered": True, "secondsToFirstAnswer": 5.0, "isTheExpectedCommit": True}
        cases = (([good, {**good, "secondsToFirstAnswer": 7.5}], 0, 7.5), ([good, {**good, "isTheExpectedCommit": False}], 1, 5.0),
                 ([good, {**good, "isTheBuild": False}], 1, 5.0), ([good, {"answered": False, "problem": "x"}], 1, None))
        for runs, code, slowest in cases:
            with self.subTest(runs=runs), tempfile.TemporaryDirectory() as place, contextlib.redirect_stdout(io.StringIO()):
                output, seen = Path(place) / "record.json", []

                def one_run(args, guide):
                    seen.append(output.exists() and len(json.loads(output.read_text())["runs"]))
                    return runs[len(seen) - 1]
                argv = ["measure", "--claude", "x", "--output", str(output), "--commit", "a" * 40, "--expect-commit", "b" * 40, "--ref", "tag", "--runs", "2"]
                with mock.patch("sys.argv", argv), mock.patch.multiple(measure, one_run=one_run, version=lambda *_: "1", commands=lambda *_: []):
                    self.assertEqual(measure.main(), code)
                self.assertEqual(seen, [False, 1])
                self.assertEqual(json.loads(output.read_text())["slowestSeconds"], slowest)

    def test_a_value_that_a_shell_would_read_as_more_is_refused(self):
        good = ["--claude", "x", "--output", "y", "--commit", "a" * 40, "--expect-commit", "b" * 40, "--ref"]
        for argv in ([*good, "a;touch x"], [*good, "a\nb"], [*good, "tag", "--commit", "main"], [*good, "tag", "--runs", "0"]):
            with self.subTest(argv), mock.patch("sys.argv", ["measure", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    measure.main()
                self.assertEqual(stopped.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
