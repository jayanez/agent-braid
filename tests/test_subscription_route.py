# SPDX-License-Identifier: AGPL-3.0-only
"""The denied variables of the subscription route, as the packaged Lightning runner reads them.

They are not in tests/test_lightning_runner.py: the assurance record of SPEC-090 holds the hash of that file."""
import unittest

from agent_braid import lightning_runner as runner


class SubscriptionRouteTests(unittest.TestCase):
    def test_a_second_paid_route_is_refused_by_name_only(self):
        for name in ("CLAUDE_CODE_USE_FOUNDRY", "AWS_BEARER_TOKEN_BEDROCK"):
            with self.subTest(name=name):
                with self.assertRaises(runner.RunnerError) as caught:
                    runner.env_gate({"HOME": "/x", name: "secret-value"})
                self.assertEqual(caught.exception.code, "paid-route-refused")
                self.assertNotIn("secret-value", str(caught.exception))

    def test_the_parent_gate_refuses_a_second_paid_route(self):
        with self.assertRaises(runner.RunnerError):
            runner.parent_gate({"CLAUDE_CODE_USE_FOUNDRY": "v"})


if __name__ == "__main__":
    unittest.main()
