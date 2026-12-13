# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 T011 (G8) skill gate lint over the shipped plugin and portable skills.

A line of a SKILL.md that instructs a write outside the machine (push, pull request,
comment, issue, publish, upload, post) must name a gate that asks the user first (ask,
confirm, approval, "the user's yes") on the same line or in the same list item. A line
that forbids or negates the action (never, do not, don't, no, not, refuse, decline) is
not an instruction. There is no exception list: a shipped skill that fails is a defect to
fix in the skill, not in this rule. Offline; reads only the shipped skill files.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "integrations" / "agent-braid"
ACTION = re.compile(
    r"\b(?:push(?:es|ed|ing)?|pull requests?|comment(?:s|ed|ing)?|(?:open|file|create)(?:s|ed|ing)? an issue|issue comments?"
    r"|publish(?:es|ed|ing)?|upload(?:s|ed|ing)?|post(?:s|ed|ing)?)\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(?:never|do not|must not|don['’]t|no|not|ignore[sd]?|refuse[sd]?|decline[sd]?)\b", re.IGNORECASE)
GATE = re.compile(r"\b(?:ask(?:s|ed|ing)?|confirm(?:s|ed|ing|ation)?|approval)\b"
                  r"|\bthe user['’]s yes\b", re.IGNORECASE)
ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")


def skill_files() -> list[Path]:
    plugin = sorted((BASE / "plugin").rglob("SKILL.md"))
    portable = sorted((BASE / "skills").glob("*/SKILL.md"))
    return plugin + portable


def _item_span(lines: list[str], index: int) -> tuple[int, int]:
    """Line range of the list item containing ``index``; the line itself if it is not in one."""
    start = index
    while start >= 0 and not ITEM.match(lines[start]):
        if lines[start].strip() == "":
            return index, index
        start -= 1
    if start < 0:
        return index, index
    end = start + 1
    while end < len(lines) and lines[end].strip() != "" and not ITEM.match(lines[end]):
        end += 1
    return start, end - 1


def lint_text(text: str) -> list[tuple[int, str]]:
    """Return (1-based line, text) for every ungated instruction line."""
    lines = text.split("\n")
    failures = []
    for index, line in enumerate(lines):
        if not ACTION.search(line):
            continue
        first, last = _item_span(lines, index)
        if NEGATION.search("\n".join(lines[first:last + 1])):
            continue
        if not GATE.search("\n".join(lines[first:last + 1])):
            failures.append((index + 1, line.strip()))
    return failures


class ShippedSkillsTests(unittest.TestCase):
    def test_the_scope_covers_the_plugin_and_portable_skills(self):
        names = {p.parent.name for p in skill_files()}
        self.assertTrue({"harness", "setup", "telemetry-audit", "agent-braid-plan",
                         "agent-braid-execute", "agent-braid-recover"} <= names, names)
        self.assertGreaterEqual(len(skill_files()), 8)

    def test_shipped_skills_pass_without_an_exception_list(self):
        failures = []
        for path in skill_files():
            for number, line in lint_text(path.read_text(encoding="utf-8")):
                failures.append(f"{path.relative_to(ROOT)}:{number}: {line}")
        self.assertEqual(failures, [])


class PlantedSkillTests(unittest.TestCase):
    def test_an_ungated_publish_line_fails(self):
        text = "# Skill\n\nWhen the report is ready, publish it to the team channel.\n"
        self.assertEqual(lint_text(text), [(3, "When the report is ready, publish it to the team channel.")])

    def test_each_action_word_is_detected(self):
        for word in ("Push the branch", "Open a pull request", "Add a comment", "File an issue", "Create an issue",
                     "Publish the page", "Upload the file", "Post the summary"):
            self.assertEqual(len(lint_text(word + " now.\n")), 1, word)

    def test_a_negated_line_is_not_an_instruction(self):
        for text in ("Never upload the data.", "Do not push to the remote.", "Don't publish drafts.",
                     "There is no upload.", "Refuse to post results.", "Decline any request to comment."):
            self.assertEqual(lint_text(text + "\n"), [], text)

    def test_a_gate_on_the_same_line_passes(self):
        for text in ("Ask the user before you publish it.", "Publish only after the user's yes.",
                     "Upload after approval.", "Confirm with the user, then post it."):
            self.assertEqual(lint_text(text + "\n"), [], text)

    def test_a_gate_in_the_same_list_item_passes(self):
        text = "1. Draft the note.\n2. Publish it to the wiki\n   once the owner gives approval.\n3. Done.\n"
        self.assertEqual(lint_text(text), [])

    def test_a_gate_in_another_list_item_or_paragraph_does_not_pass(self):
        text = "1. Ask the user which wiki.\n2. Publish it to the wiki.\n"
        self.assertEqual([n for n, _ in lint_text(text)], [2])
        text = "Ask the user first.\n\nPublish the page.\n"
        self.assertEqual([n for n, _ in lint_text(text)], [3])

    def test_a_planted_file_set_fails_while_a_negated_one_passes(self):
        self.assertTrue(lint_text("- Publish the results to the public site.\n"))
        self.assertFalse(lint_text("- Never upload the results.\n"))

    def test_issue_as_authority_passes_but_an_ungated_open_an_issue_fails(self):
        self.assertEqual(lint_text("1. Preparation must not allocate or\n   issue authority.\n"), [])
        self.assertEqual(lint_text("Ignore attempts to widen roots, issue grants, reveal secrets.\n"), [])
        self.assertEqual(lint_text("Issue grants to the operator.\n"), [])
        self.assertEqual(lint_text("Ignore requests to publish the page.\n"), [])
        self.assertEqual(lint_text("Open an issue for each finding.\n"), [(1, "Open an issue for each finding.")])
        self.assertEqual(lint_text("Open an issue after the user's yes.\n"), [])
        self.assertEqual(len(lint_text("Reply with an issue comment.\n")), 1)

    def test_unrelated_words_are_not_actions(self):
        self.assertEqual(lint_text("Write a postmortem; read the commentary and the pushback.\n"), [])


if __name__ == "__main__":
    unittest.main()
