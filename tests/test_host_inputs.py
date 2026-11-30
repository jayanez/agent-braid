# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T004: every host input accepts both Claude Code spellings and keeps its refusals.

Each ``--host`` option normalizes through ``host_registry.input_type`` to the surface's stored spelling
before ``choices`` is checked, so ``claude`` and ``claude-code`` select the same host and an unsupported
or unknown value is refused with the same text and exit status as the literal option it replaced
(REQ-004, REQ-005). The fixture-level comparison of whole command outputs is ``scripts/host_scan.py``.
"""
import argparse
import contextlib
import io
from pathlib import Path
import unittest

from agent_braid import host_registry, plugin_cli, tooling_cli, view_cli
from agent_braid.tooling_install import Selection

# (subcommand path, capability, the literal choices of the option before T004, extra required arguments)
OPTIONS = (
    (("plugin", "legacy"), "plugin-assets", ("codex", "claude", "opencode"), ()),
    (("tooling", "configure"), "plugin-assets", ("codex", "claude", "opencode"),
     ("--scope", "user", "--source-root", "s", "--result-root", "r")),
    (("view", "env"), "viewer-hosts", ("claude", "codex"), ()),
)


def _parser(add):
    parser = argparse.ArgumentParser(prog="agent-braid")
    add(parser.add_subparsers(dest="command", required=True))
    return parser


def _current(command):
    return _parser({"plugin": plugin_cli.add_parser, "tooling": tooling_cli.add_parser, "view": view_cli.add_parser}[command])


def _literal(path, choices, extra_names):
    """The option as it was before T004: literal choices, no type."""
    parser = argparse.ArgumentParser(prog="agent-braid")
    command = parser.add_subparsers(dest="command", required=True).add_parser(path[0])
    sub = command.add_subparsers(dest="sub", required=True).add_parser(path[1])
    sub.add_argument("--host", choices=choices, required=True)
    for name in extra_names:
        sub.add_argument(name)
    return parser


def _parse(parser, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            return parser.parse_args(argv), 0, out.getvalue(), err.getvalue()
        except SystemExit as exc:
            return None, exc.code, out.getvalue(), err.getvalue()


class HostOptionTest(unittest.TestCase):
    def test_both_spellings_select_the_stored_spelling(self):
        for path, capability, choices, extra in OPTIONS:
            stored = dict(zip(host_registry.hosts_with(capability), host_registry.stored(capability)))
            for value in ("claude", "claude-code"):
                with self.subTest(path=path, value=value):
                    args, code, _, _ = _parse(_current(path[0]), [*path, "--host", value, *extra])
                    self.assertEqual((code, args.host), (0, stored["claude-code"]))
            for value in choices:
                with self.subTest(path=path, value=value):
                    self.assertEqual(_parse(_current(path[0]), [*path, "--host", value, *extra])[0].host, value)

    def test_refusals_match_the_literal_option(self):
        # Unsupported and unknown values: same exit status, same stderr bytes, no stdout.
        for path, capability, choices, extra in OPTIONS:
            literal = _literal(path, choices, extra[::2])
            for value in ("opencode", "codex", "bogus", "Claude", "", "claude_code"):
                if value in choices:
                    continue
                with self.subTest(path=path, value=value):
                    _, code, out, err = _parse(_current(path[0]), [*path, "--host", value, *extra])
                    _, old_code, _, old_err = _parse(literal, [*path, "--host", value, *extra])
                    self.assertEqual((code, out), (2, ""))
                    self.assertEqual(old_code, 2)
                    self.assertEqual(err.splitlines()[-1], old_err.splitlines()[-1])

    def test_help_keeps_the_stored_choices(self):
        for path, _, choices, _ in OPTIONS:
            with self.subTest(path=path):
                _, code, out, _ = _parse(_current(path[0]), [*path, "--help"])
                self.assertEqual(code, 0)
                self.assertIn("--host {" + ",".join(choices) + "}", " ".join(out.split()))

    def test_input_type_refuses_an_unknown_capability(self):
        with self.assertRaises(ValueError):
            host_registry.input_type("nope")


class SelectionTest(unittest.TestCase):
    def _selection(self, host):
        return Selection(host=host, scope="user", source_root=Path("s"), result_root=Path("r"))

    def test_both_spellings_select_the_stored_spelling(self):
        # The installer keys its profiles and receipts by the stored spelling (REQ-005).
        for value, stored in (("claude", "claude"), ("claude-code", "claude"), ("codex", "codex"),
                              ("opencode", "opencode")):
            with self.subTest(value=value):
                self.assertEqual(self._selection(value).host, stored)

    def test_unknown_values_are_kept_for_the_existing_refusal(self):
        for value in ("bogus", "Claude", ""):
            with self.subTest(value=value):
                selection = self._selection(value)
                self.assertEqual(selection.host, value)
                with self.assertRaisesRegex(Exception, "unsupported host"):
                    selection.paths()


if __name__ == "__main__":
    unittest.main()
