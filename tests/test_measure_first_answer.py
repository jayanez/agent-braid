# SPDX-License-Identifier: AGPL-3.0-only
"""The parts of scripts/measure_first_answer.py that need no network and no host."""

from pathlib import Path
import shutil
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
