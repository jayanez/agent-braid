# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T004: every migrated host input accepts both Claude Code spellings and keeps its refusals.

Each ``--host`` option normalizes through ``host_registry.input_type`` to the surface's stored spelling
before ``choices`` is checked, so ``claude`` and ``claude-code`` select the same host and an unsupported
or unknown value is refused with the same text and exit status as the literal option it replaced
(REQ-004, REQ-005). The Lightning and tooling-measurement inputs (plan sites 7 and 16) are held for T005.
The fixture-level comparison of whole command outputs is ``scripts/host_scan.py``.
"""
import argparse
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agent_braid import host_registry, plugin_cli, plugin_legacy, tooling_cli, view_cli
from agent_braid.tooling_install import InstallationRefused, Selection

_ADDERS = {"plugin": plugin_cli.add_parser, "tooling": tooling_cli.add_parser, "view": view_cli.add_parser}
_TOOLING = ("--scope", "user", "--source-root", "s", "--result-root", "r")
# (subcommand path, capability, the literal choices of the option before T004, extra required options)
OPTIONS = (
    (("plugin", "legacy"), "plugin-assets", ("codex", "claude", "opencode"), ()),
    *((("tooling", name), "plugin-assets", ("codex", "claude", "opencode"), _TOOLING)
      for name in ("configure", "install", "doctor", "update", "uninstall")),
    (("view", "env"), "viewer-hosts", ("claude", "codex"), ()),
)


def _current(command):
    parser = argparse.ArgumentParser(prog="agent-braid")
    _ADDERS[command](parser.add_subparsers(dest="command", required=True))
    return parser


def _literal(path, choices, extra):
    """The option as it was before T004: literal choices, no type."""
    parser = argparse.ArgumentParser(prog="agent-braid")
    command = parser.add_subparsers(dest="command", required=True).add_parser(path[0])
    sub = command.add_subparsers(dest="sub", required=True).add_parser(path[1])
    sub.add_argument("--host", choices=choices, required=True)
    for name in extra:
        if name.startswith("--"):
            sub.add_argument(name)
    return parser


def _parse(parser, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            return parser.parse_args(argv), 0, out.getvalue(), err.getvalue()
        except SystemExit as exc:
            return None, exc.code, out.getvalue(), err.getvalue()


def _host_action(path):
    parser = _current(path[0])
    for name in path:
        parser = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices[name]
    return next(a for a in parser._actions if "--host" in a.option_strings)


class HostOptionTest(unittest.TestCase):
    def test_each_option_uses_its_capability(self):
        # The literal choices equal the capability's stored spellings, so a mis-wired capability shows.
        for path, capability, choices, _ in OPTIONS:
            with self.subTest(path=path):
                self.assertEqual(tuple(_host_action(path).choices), choices)
                self.assertEqual(host_registry.stored(capability), choices)

    def test_both_spellings_select_the_stored_spelling(self):
        for path, capability, choices, extra in OPTIONS:
            claude = host_registry.stored_input("claude-code", capability)
            for value in ("claude", "claude-code"):
                with self.subTest(path=path, value=value):
                    args, code, _, err = _parse(_current(path[0]), [*path, "--host", value, *extra])
                    self.assertEqual(code, 0, err)
                    self.assertEqual(args.host, claude)
            for value in choices:
                with self.subTest(path=path, value=value):
                    self.assertEqual(_parse(_current(path[0]), [*path, "--host", value, *extra])[0].host, value)

    def test_refusals_match_the_literal_option(self):
        # Unsupported and unknown values: same exit status, same stderr line, no stdout.
        for path, _, choices, extra in OPTIONS:
            literal = _literal(path, choices, extra)
            for value in ("opencode", "codex", "bogus", "Claude", "", "claude_code"):
                if value in choices:
                    continue
                with self.subTest(path=path, value=value):
                    _, code, out, err = _parse(_current(path[0]), [*path, "--host", value, *extra])
                    _, old_code, _, old_err = _parse(literal, [*path, "--host", value, *extra])
                    self.assertEqual((code, out, old_code), (2, "", 2))
                    self.assertEqual(err.splitlines()[-1], old_err.splitlines()[-1])

    def test_doctor_accepts_every_plugin_host_in_either_spelling(self):
        # OpenCode only until 2026-12-24; doctor now names the commands of each plugin host.
        for value, stored in (("claude", "claude"), ("claude-code", "claude"), ("codex", "codex"), ("opencode", "opencode")):
            with self.subTest(value=value):
                args, code, _, err = _parse(_current("plugin"), ["plugin", "doctor", "--host", value])
                self.assertEqual(code, 0, err)
                self.assertEqual(args.host, stored)
        _, code, _, err = _parse(_current("plugin"), ["plugin", "doctor", "--host", "bogus"])
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)

    def test_alias_of_an_unsupported_host_is_not_accepted(self):
        # Negative control (procedure_004): a capability without Claude Code must not take its alias.
        patched = {**host_registry.CAPABILITIES, "viewer-hosts": ("codex",)}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            to_stored = host_registry.input_type("viewer-hosts")
            self.assertEqual((to_stored("claude"), to_stored("claude-code"), to_stored("codex")),
                             ("claude", "claude-code", "codex"))
            parser = argparse.ArgumentParser()
            parser.add_argument("--host", type=to_stored, choices=host_registry.stored("viewer-hosts"))
            self.assertEqual(_parse(parser, ["--host", "claude-code"])[1], 2)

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

    def test_selection_stores_either_spelling(self):
        # The installer keys its profiles and receipts by the stored spelling (REQ-005).
        for value, stored in (("claude", "claude"), ("claude-code", "claude"), ("codex", "codex"),
                              ("opencode", "opencode")):
            with self.subTest(value=value):
                self.assertEqual(self._selection(value).host, stored)

    def test_unknown_values_keep_the_existing_refusal(self):
        for value in ("bogus", "Claude", ""):
            with self.subTest(value=value):
                selection = self._selection(value)
                self.assertEqual(selection.host, value)
                with self.assertRaisesRegex(InstallationRefused, "unsupported host"):
                    selection.paths()

    def test_legacy_selection_matches_either_spelling(self):
        # A claude receipt passes the host check for both spellings; a codex request is still refused.
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory).resolve() / "receipt.json"
            receipt.write_text('{"host": "claude", "scope": "user", "sourceRoot": "/nonexistent/s", '
                               '"resultRoot": "/nonexistent/r", "serverName": "agent-braid"}', encoding="utf-8")
            for value in ("claude", "claude-code"):
                with self.subTest(value=value), self.assertRaises(Exception) as caught:
                    plugin_legacy.selection(value, receipt)
                self.assertNotIn("matching user-scoped", str(caught.exception))
            with self.assertRaisesRegex(Exception, "matching user-scoped"):
                plugin_legacy.selection("codex", receipt)

if __name__ == "__main__":
    unittest.main()
