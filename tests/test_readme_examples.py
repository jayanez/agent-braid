# SPDX-License-Identifier: AGPL-3.0-only
"""The example outputs printed in the README are what the commands print."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# A ``bash`` block with one ``agent-braid analyze`` command, then the ``text`` block with its output.
EXAMPLE = re.compile(r"```bash\n\.venv/bin/agent-braid (analyze \S+ --format text)\n```\n\n```text\n(.*?)```\n", re.S)


class ReadmeExampleTests(unittest.TestCase):
    def test_every_analyze_example_prints_the_block_that_follows_it(self):
        examples = EXAMPLE.findall((ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([command.split()[1] for command, _ in examples],
                         ["examples/analysis/file-edits.json", "examples/analysis/file-edits-conflict.json"])
        for command, printed in examples:
            with self.subTest(command=command):
                done = subprocess.run([sys.executable, "-m", "agent_braid", *command.split()], cwd=ROOT,
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
                # The command ends its output with an empty line that the block leaves out.
                self.assertEqual(done.stdout.rstrip("\n"), printed.rstrip("\n"))


if __name__ == "__main__":
    unittest.main()
