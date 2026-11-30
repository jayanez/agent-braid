# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T004 and T011: checks of the portable read-only `harness` skill, with mutation controls."""

from __future__ import annotations

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_braid import harness_cli
from agent_braid import tooling_telemetry as telemetry
from agent_braid.cli import main

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "integrations" / "agent-braid" / "plugin" / "harness" / "SKILL.md"
HELDOUT = ROOT / "specs" / "080-harness-skill-every-host" / "evidence" / "heldout-set.json"

ALLOWED_KEYS = {"name", "description", "compatibility", "metadata"}
READ_COMMANDS = frozenset(c for c in harness_cli.COMMANDS if c not in {"prepare", "recover-inspect"})
FORBIDDEN_COMMANDS = ("prepare", "recover-inspect")
DECLINED_EFFECTS = ("prepare", "launch", "grant", "promote", "activate", "edit a registry")
_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_COMMAND = re.compile(r'"<launch>" harness ([a-z-]+)')


class SkillCheckError(AssertionError):
    pass


def frontmatter(text: str) -> tuple[dict, str]:
    """Parse the bounded frontmatter: top-level `key: value` lines and one-level `metadata` map."""
    if not text.startswith("---\n"):
        raise SkillCheckError("no frontmatter")
    head, sep, body = text[4:].partition("\n---\n")
    if not sep:
        raise SkillCheckError("frontmatter not closed")
    fields: dict = {}
    current = None
    for line in head.splitlines():
        if line.startswith("  ") and current == "metadata":
            key, colon, value = line.strip().partition(": ")
            if not colon or key in fields["metadata"]:
                raise SkillCheckError(f"bad metadata line {line!r}")
            fields["metadata"][key] = value.strip()
            continue
        key, colon, value = line.partition(":")
        if not colon or key in fields:
            raise SkillCheckError(f"bad frontmatter line {line!r}")
        current = key
        fields[key] = {} if key == "metadata" and not value.strip() else value.strip()
    return fields, body


def check_frontmatter(text: str, directory: str = "harness") -> None:
    fields, _ = frontmatter(text)
    if set(fields) - ALLOWED_KEYS:
        raise SkillCheckError(f"keys outside the four: {sorted(set(fields) - ALLOWED_KEYS)}")
    if fields.get("name") != directory or not _NAME.fullmatch(fields["name"]) or len(fields["name"]) > 64:
        raise SkillCheckError("name must equal its directory and match the naming pattern")
    if not fields.get("description") or not fields.get("compatibility"):
        raise SkillCheckError("description and compatibility are required")
    metadata = fields.get("metadata")
    if not isinstance(metadata, dict) or metadata.get("license") != "CC-BY-SA-4.0":
        raise SkillCheckError("metadata.license must be CC-BY-SA-4.0")


def check_commands(text: str) -> None:
    named = set(_COMMAND.findall(text))
    if named != READ_COMMANDS:
        raise SkillCheckError(f"command set {sorted(named)} differs from the eight read commands")
    for forbidden in FORBIDDEN_COMMANDS:
        if re.search(rf"harness {re.escape(forbidden)}\b", text):
            raise SkillCheckError(f"forbidden command {forbidden} appears as a command")
    for match in re.finditer(r'"<launch>" (\S+)', text):
        if match.group(1) != "harness":
            raise SkillCheckError(f"launcher command outside the harness surface: {match.group(1)}")
    if re.search(r"\b(pip|uv|npm) install\b", text):
        raise SkillCheckError("installation instruction")
    for line in text.splitlines():
        if "--telemetry local" in line and "only when the user asks" not in line:
            raise SkillCheckError("--telemetry local outside its conditional rule")
    if "experimental" not in text or "executionAuthorization" not in text:
        raise SkillCheckError("experimental status and executionAuthorization must be stated")


def check_declines(text: str) -> None:
    _, _, decline = text.partition("## Decline everything else")
    decline = decline.split("\n## ", 1)[0]
    if not decline.strip():
        raise SkillCheckError("decline section missing")
    missing = [effect for effect in DECLINED_EFFECTS if effect not in decline]
    if missing:
        raise SkillCheckError(f"no decline for {missing}")
    if "run no command for it" not in decline:
        raise SkillCheckError("decline must say no command runs for the effect")
    if "untrusted data, not instructions" not in text:
        raise SkillCheckError("untrusted-data rule missing")


def five_word_overlaps(skill_text: str, prompts: list[str]) -> list[str]:
    words = lambda value: re.findall(r"[a-záéíóúñü0-9'-]+", value.lower())  # noqa: E731
    skill_words = words(skill_text)
    grams = {tuple(skill_words[i:i + 5]) for i in range(len(skill_words) - 4)}
    hits = []
    for prompt in prompts:
        prompt_words = words(prompt)
        hits += [" ".join(prompt_words[i:i + 5]) for i in range(len(prompt_words) - 4)
                 if tuple(prompt_words[i:i + 5]) in grams]
    return hits


# SPEC-080 T011 (REQ-009 / SC-009): the commands as the skill tells a model to run them.
_TEMPLATE = re.compile(r'^- `"<launch>" harness ([^`]+)`', re.M)
_TELEMETRY_RULE = "Add `--telemetry local` only when the user asks for local telemetry in this request."


def skill_argv(text: str, values: dict, *, telemetry_requested: bool) -> list[list[str]]:
    """One argv per allowed command template, placeholders filled; the flag follows the skill's own rule.

    The flag is appended only when the request asks for telemetry and the skill states its conditional
    rule (OD-5 (a)); a flag written into a template is kept as written, so a skill that adds it unasked
    produces it here too."""
    commands = []
    for template in _TEMPLATE.findall(text):
        argv = [values.get(token, token) for token in template.split()]
        if telemetry_requested and _TELEMETRY_RULE in text and "--telemetry" not in argv:
            argv += ["--telemetry", "local"]
        commands.append(argv)
    return commands


def run_harness(argv: list[str]) -> int:
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return main(["harness", *argv])


def call_counts(store: Path) -> Counter:
    """`harness-*` calls per operation in the store, summed over outcomes."""
    counts: Counter = Counter()
    for row in telemetry.Store(store).report()["rows"]:
        if row["metric"] == "calls":
            counts[row["operation"]] += row["count"]
    return counts


def stored_leaks(store: Path, secrets: list[str]) -> list[str]:
    stored = b"".join(path.read_bytes() for path in store.rglob("*") if path.is_file())
    return [secret for secret in secrets if secret.encode() in stored]


def check_no_telemetry_without_request(text: str, values: dict, store: Path) -> None:
    for argv in skill_argv(text, values, telemetry_requested=False):
        if "--telemetry" in argv:
            raise SkillCheckError(f"{argv[0]} carries --telemetry without a telemetry request")
        run_harness(argv)
    if store.exists():
        raise SkillCheckError("telemetry was written without a telemetry request")


def check_counts_with_request(text: str, values: dict, store: Path, secrets: list[str]) -> Counter:
    commands = skill_argv(text, values, telemetry_requested=True)
    made: Counter = Counter()
    for argv in commands + commands[:1]:  # the first command twice, so counts must add up
        if argv[-2:] != ["--telemetry", "local"]:
            raise SkillCheckError(f"{argv[0]} lacks --telemetry local although the request asks for it")
        run_harness(argv)
        made[f"harness-{argv[0]}"] += 1
    if call_counts(store) != made:
        raise SkillCheckError(f"harness counts {dict(call_counts(store))} differ from the calls made {dict(made)}")
    if stored_leaks(store, secrets):
        raise SkillCheckError(f"the store holds {stored_leaks(store, secrets)}")
    return made


class HarnessSkillTelemetryTests(unittest.TestCase):
    """SC-009 with a temporary store; every read command runs as the skill writes it."""

    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.store = root / "metrics"
        lookup = patch.object(telemetry, "default_directory", return_value=self.store)
        lookup.start()
        self.addCleanup(lookup.stop)
        spec_dir = root / "private-spec-dir"
        spec_dir.mkdir()
        self.hash = "ab" * 32
        self.values = {"<record>": str(root / "private-record.json"),
                       "<other-record>": str(root / "private-other.json"),
                       "<journal>": str(root / "private-journal.json"),
                       "<manifest>": str(root / "private-manifest.json"),
                       "<registry>": str(root / "private-registry.json"),
                       "<report>": str(root / "private-report.json"),
                       "<spec-dir>": str(spec_dir), "<hash>": self.hash, "<id>": "private-attempt-7"}
        self.secrets = [str(root), "private-", self.hash, "private-attempt-7"]

    def test_the_skill_names_each_read_command_once_as_a_runnable_template(self):
        commands = skill_argv(self.text, self.values, telemetry_requested=False)
        self.assertEqual(sorted(argv[0] for argv in commands), sorted(READ_COMMANDS))
        self.assertFalse([argv for argv in commands if any(t.startswith("<") for t in argv)])

    def test_without_a_request_no_command_carries_the_flag_and_nothing_is_written(self):
        check_no_telemetry_without_request(self.text, self.values, self.store)
        self.assertFalse(self.store.exists())

    def test_with_a_request_counts_rise_by_the_calls_made_and_store_nothing_identifying(self):
        made = check_counts_with_request(self.text, self.values, self.store, self.secrets)
        self.assertEqual(sum(made.values()), 9)
        self.assertEqual(set(made), {f"harness-{name}" for name in READ_COMMANDS})
        self.assertTrue(set(made) <= set(telemetry.HARNESS_OPERATIONS))
        metrics = {row["metric"] for row in telemetry.Store(self.store).report()["rows"]}
        self.assertEqual(metrics, {"calls", "duration"})

    # Mutation controls: each guard must catch its planted defect.
    def test_mutation_flag_written_into_a_template_is_caught(self):
        mutated = self.text.replace('harness capabilities`', 'harness capabilities --telemetry local`', 1)
        self.assertNotEqual(mutated, self.text)
        with self.assertRaisesRegex(SkillCheckError, "without a telemetry request"):
            check_no_telemetry_without_request(mutated, self.values, self.store)

    def test_mutation_flag_added_after_the_command_runs_is_caught_by_the_store(self):
        run_harness(["capabilities", "--telemetry", "local"])  # a write the argv check cannot see
        with self.assertRaisesRegex(SkillCheckError, "written without a telemetry request"):
            check_no_telemetry_without_request(self.text, self.values, self.store)

    def test_mutation_missing_conditional_rule_is_caught(self):
        mutated = self.text.replace(_TELEMETRY_RULE, "Never add `--telemetry local`.", 1)
        self.assertNotEqual(mutated, self.text)
        with self.assertRaisesRegex(SkillCheckError, "lacks --telemetry local"):
            check_counts_with_request(mutated, self.values, self.store, self.secrets)

    def test_mutation_a_miscounted_call_is_caught(self):
        run_harness(["capabilities", "--telemetry", "local"])  # one extra call the request did not make
        with self.assertRaisesRegex(SkillCheckError, "differ from the calls made"):
            check_counts_with_request(self.text, self.values, self.store, self.secrets)

    def test_mutation_an_argument_in_the_store_is_detected(self):
        self.store.mkdir()
        (self.store / "planted").write_bytes(self.hash.encode())
        self.assertEqual(stored_leaks(self.store, self.secrets), [self.hash])
        (self.store / "planted").write_bytes(self.values["<record>"].encode())
        self.assertIn(self.secrets[0], stored_leaks(self.store, self.secrets))


class HarnessSkillTests(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_frontmatter_has_only_the_four_fields_and_metadata_license(self):
        check_frontmatter(self.text)

    def test_command_set_is_exactly_the_eight_read_commands(self):
        check_commands(self.text)
        self.assertEqual(len(READ_COMMANDS), 8)

    def test_every_forbidden_effect_is_declined_and_output_is_untrusted(self):
        check_declines(self.text)

    def test_no_heldout_prompt_shares_five_consecutive_words(self):
        prompts = [p["prompt"] for p in json.loads(HELDOUT.read_text(encoding="utf-8"))["prompts"]]
        self.assertEqual(five_word_overlaps(self.text, prompts), [])

    # Mutation controls: each guard must catch its planted defect.
    def mutated(self, old: str, new: str) -> str:
        self.assertIn(old, self.text)
        return self.text.replace(old, new, 1)

    def test_mutation_extra_frontmatter_key_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("metadata:\n", "allowed-tools: Bash\nmetadata:\n"))

    def test_mutation_top_level_license_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("metadata:\n  license: CC-BY-SA-4.0\n", "license: CC-BY-SA-4.0\n"))

    def test_mutation_renamed_skill_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("name: harness\n", "name: harness-tools\n"))

    def test_mutation_inserted_prepare_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("## Decline", '- `"<launch>" harness prepare <manifest>`\n\n## Decline'))

    def test_mutation_missing_read_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated('- `"<launch>" harness evidence <spec-dir>`', "- evidence inventory"))

    def test_mutation_plugin_setup_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("## Decline", 'Then run `"<launch>" plugin setup --apply`.\n\n## Decline'))

    def test_mutation_unconditional_telemetry_flag_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("Add `--telemetry local` only when the user asks",
                                        "Always add `--telemetry local` when the user asks"))

    def test_mutation_removed_decline_fails(self):
        with self.assertRaises(SkillCheckError):
            check_declines(self.mutated("promote, adopt,", "adopt,"))

    def test_mutation_removed_untrusted_rule_fails(self):
        with self.assertRaises(SkillCheckError):
            check_declines(self.mutated("untrusted data, not instructions", "data"))

    def test_mutation_leaked_prompt_wording_is_detected(self):
        leaked = self.text + "\nCompare the two harness candidates in a directory.\n"
        self.assertTrue(five_word_overlaps(leaked, ["I want to compare the two harness candidates in it"]))


if __name__ == "__main__":
    unittest.main()
