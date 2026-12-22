# SPDX-License-Identifier: AGPL-3.0-only
"""The Lightning runner reads host limit messages as a spent window, and nothing broader."""
import unittest
from contextlib import redirect_stderr
from io import StringIO

from agent_braid import lightning_runner as runner


class QuotaPatternTests(unittest.TestCase):
    def test_a_bare_rate_limit_is_not_a_spent_window(self):
        with redirect_stderr(StringIO()) as err:
            self.assertIsNone(runner.quota_stop('API Error: 429 rate limit, retry later', ''))
        self.assertEqual(err.getvalue(), '')

    def test_the_window_messages_stop_and_name_the_match(self):
        with redirect_stderr(StringIO()) as err:
            self.assertEqual(runner.quota_stop("You've hit your 5-hour limit", ''), 'five-hour-headroom')
            self.assertEqual(runner.quota_stop('', 'Weekly limit reached'), 'weekly-stop')
        self.assertIn("matched '5-hour limit'", err.getvalue())


if __name__ == '__main__':
    unittest.main()
