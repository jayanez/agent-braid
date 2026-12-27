# SPDX-License-Identifier: AGPL-3.0-only
"""The parts of scripts/measure_first_answer.py that need no network and no host."""

import contextlib
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from scripts import measure_first_answer as measure

GUIDE = (Path(__file__).resolve().parents[1] / "docs/pilot/GUIDE.md").read_text(encoding="utf-8")


class FirstAnswerTests(unittest.TestCase):
    def test_the_commands_are_the_ones_of_the_guide_with_two_words_filled_in(self):
        lines = measure.commands(GUIDE, "a" * 40, "candidate")
        self.assertIn("\n".join(lines), GUIDE.replace("<commit>", "a" * 40).replace("<tag>", "candidate"))
        self.assertIn("a" * 40, lines[0])
        self.assertTrue(lines[1].endswith("--ref candidate"))
        with self.assertRaises(SystemExit):
            measure.commands(GUIDE.replace('"$AB" plugin register', ""), "a", "b")

    def test_the_expected_answer_has_one_line_for_each_pair_of_the_example(self):
        names = [line.split(":")[0] for line in measure.expected(GUIDE)]
        branches = list(measure.BRANCHES)
        self.assertEqual(names, [f"{left} / {right}" for index, left in enumerate(branches) for right in branches[index + 1:]])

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

    def test_a_value_that_a_shell_would_read_as_more_is_refused(self):
        good = ["--claude", "x", "--output", "y", "--commit", "a" * 40, "--expect-commit", "b" * 40, "--ref"]
        for argv in ([*good, "a;touch x"], [*good, "a\nb"], [*good, "tag", "--commit", "main"]):
            with self.subTest(argv), mock.patch("sys.argv", ["measure", *argv]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    measure.main()
                self.assertEqual(stopped.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
