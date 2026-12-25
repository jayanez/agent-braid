#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-094 T015: does this exact build carry the notices companion in the variant that the release is meant to have?

    python3 scripts/check_notices_release.py BUILD --variant none
    python3 scripts/check_notices_release.py BUILD --variant inbox --release-notes NOTES.md
    python3 scripts/check_notices_release.py BUILD --variant full --measurement WORK --ledger LEDGER

``BUILD`` is the output directory of ``build_native_plugin.py``, or the ``agent-braid-plugin.tar.gz`` of its workflow. The variant
is always named: ``none`` has no companion, ``inbox`` registers only the inbox events (H3 to H6), ``full`` registers the checks for
conflicts too (H1 and H2). A build with another variant is refused, so nobody publishes one by accident.

Refused are also: a catalog that sends the host to another place than the directories that are checked here, or anything beside
them in ``plugins/``; a registration outside the closed table; a hook on ``Edit``, ``Write`` or ``NotebookEdit`` (piece 4) or a
``braid-gate`` command (piece 5); a companion that does not say that it is experimental; and a pilot text that names
``--with-notices`` when the build has no companion. ``inbox`` needs release notes in which a line begins with ``No notice is sent
because`` and the reason.

``full`` needs the work directory of the seeded measurement (T012), at the place where it was made, and its ledger. The answer is
computed here with the ``summary`` command of ``spec094_measure.py``, which checks the plan, the chain of the results, the ledger and
the stops; no printed summary is taken. It must allow the registration, and both plugins must be the measured ones, byte for byte. The
command refuses when the protocol or its own sources are not those of the plan, so run this in the checkout of the measurement. The
chain has no key: it shows a changed line, and not a whole measurement that somebody invented together with its ledger.

It starts nothing and changes nothing. It does not repeat the check of the inventories, nor the comparison of two builds: these are in
``qualify_beta_candidate.py``, and the ``treeSha256`` printed here says that both looked at the same bytes. The main plugin is checked
by the names of its files only: hooks, commands, workflows and ``braid-gate`` are refused; an agent, a settings file or hooks in the
text of a skill are not seen. Of the two catalogs only the one of Claude Code is read. Exit status: 0; 64 with one JSON line on stderr
when it refuses; 2 when an argument has a wrong form.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.beta_session_ledger import LedgerRefusal  # noqa: E402
from scripts.build_native_plugin import NOTICES_FILES  # noqa: E402
from scripts.spec094_measure import COMPANION, EXIT_REFUSED, MAIN, Refused, execute, read_object, refuse, tree_digest  # noqa: E402

VARIANTS = ("none", "inbox", "full")
CATALOG = ".claude-plugin/marketplace.json"
MANIFEST = ".claude-plugin/plugin.json"
PILOT_TEXTS = ("GUIDE.md", "EXAMPLES.md", "ADMIN_GUIDE.md")  # the README of the kit describes the builds, so it is not one of them
OPTION = "--with-notices"
# At the start of a line, so that no other sentence turns its meaning; the text may be wrapped, within one paragraph.
WHY = re.compile("^" + r"(?:[ \t]+|[ \t]*\n[ \t]*)".join("No notice is sent because".split() + [r"(?=\w)"]), re.M)
EDITORS = ("Edit", "Write", "NotebookEdit")
# What a manifest or a catalog entry may say. Any other key could add a hook, a command or another component.
KEYS = {"name", "version", "description", "author", "license", "homepage", "repository", "engines", "source"}
NOT_CHECKED = ("the host observations of T007, T008 and T010, the security review (T014) and the reviewer of the pilot gate, who can "
               "refuse H1 and H2; the inventories and the second build are checked by qualify_beta_candidate.py")


def _handler(name: str, **more: Any) -> dict:
    return {"type": "command", "command": f'"${{CLAUDE_PLUGIN_ROOT}}"/scripts/notify-hook.sh {name}', **more}


# The registration table of the specification: event, matcher, hook.
CHECKS = [("Stop", None, _handler("H1", **{"async": True})),
          ("PreToolUse", "Bash", _handler("H2", **{"if": "Bash(git *)", "timeout": 6, "onFailure": "continue"}))]
INBOX = [("Stop", None, _handler("H3", **{"async": True})),
         ("PreToolUse", "AskUserQuestion", _handler("H4", **{"async": True})),
         ("PermissionRequest", "Bash|Edit|Write|NotebookEdit|WebFetch|WebSearch|Agent|Skill", _handler("H5", **{"async": True})),
         ("PermissionRequest", "^mcp__", _handler("H5", **{"async": True})),
         ("Notification", "permission_prompt|idle_prompt|elicitation_dialog|elicitation_url_dialog|elicitation_complete|"
                          "elicitation_response|agent_needs_input|agent_completed", _handler("H6", **{"async": True}))]
TABLE = CHECKS + INBOX


@contextmanager
def opened(package: Path) -> Iterator[Path]:
    """The marketplace directory of the build; an archive is unpacked in a temporary directory."""
    if package.is_dir():
        yield package
        return
    with tempfile.TemporaryDirectory() as scratch:
        try:
            with tarfile.open(package, "r:gz") as stream:
                stream.extractall(scratch, filter="data")
        except (OSError, tarfile.TarError):
            refuse("package", f"{package.name} is neither the directory of a build nor its archive")
        yield Path(scratch) / "build"


def reaches(matcher: str | None, tool: str) -> bool:
    """The documented rule of the host: no matcher or ``*`` is every tool, then a list of names, or a regular expression."""
    if matcher in (None, "", "*"):
        return True
    if re.fullmatch(r"[A-Za-z0-9_\- ,|]*", matcher):
        return tool in re.split(r"\s*[,|]\s*", matcher.strip())
    try:
        return re.search(matcher, tool) is not None
    except re.error:
        return True


def known_keys(value: Mapping[str, Any], where: str) -> None:
    if extra := sorted(value.keys() - KEYS):
        refuse("manifest-key", f"{where} has {', '.join(extra)}; it may only describe the plugin")


def top(name: str) -> str:
    return name.partition("/")[0]


def check_files(plugin: Path) -> set[str]:
    """No piece 5 in a plugin, by the names of its files; a symbolic link counts as a file, because the search does not go
    behind it. The packaged Python runtime is not looked at. Returns the names."""
    names = {path.relative_to(plugin).as_posix() for path in plugin.rglob("*") if path.is_symlink() or not path.is_dir()}
    names = {name for name in names if not name.startswith("runtime/")}
    if found := sorted(name for name in names if top(name) in ("commands", "workflows") or "braid-gate" in name):
        refuse("piece-5", f"{plugin.name} has {found[0]}: a braid-gate command (piece 5) is not part of a release")
    return names


def registrations(companion: Path) -> list[tuple]:
    value = read_object(companion / "hooks/hooks.json", "package", hooks=dict)
    if set(value) != {"hooks"}:
        refuse("registration-table", "hooks.json has another key than hooks")
    found = []
    for event, groups in value["hooks"].items():
        for group in groups:
            if not group.keys() <= {"matcher", "hooks"}:
                refuse("registration-table", f"a group of {event} has another key than matcher and hooks")
            found += [(event, group.get("matcher"), hook) for hook in group["hooks"]]
    return found


def variant_of(companion: Path) -> str:
    """The variant that the registrations are, exactly."""
    def same(first: Sequence, second: Sequence) -> bool:
        return sorted(json.dumps(row, sort_keys=True) for row in first) == sorted(json.dumps(row, sort_keys=True) for row in second)

    found = registrations(companion)
    if same(found, TABLE):
        return "full"
    if same(found, INBOX):
        return "inbox"
    for event, matcher, _hook in (row for row in found if row not in TABLE and "ToolUse" in row[0]):
        if tools := [tool for tool in EDITORS if reaches(matcher, tool)]:
            refuse("piece-4", f"a hook of {event} runs on {', '.join(tools)}: piece 4 is not part of a release")
    refuse("registration-table", "the hooks are neither the closed table (H1 to H6) nor its inbox part (H3 to H6)")


def check_companion(companion: Path, entry: Mapping[str, Any]) -> str:
    names = check_files(companion)
    known_keys(manifest := read_object(companion / MANIFEST, "package"), "the manifest of the companion")
    if names != NOTICES_FILES.keys() | {"package-inventory.json"}:
        refuse("companion-layout", f"other files than {', '.join(sorted(NOTICES_FILES))}")
    variant = variant_of(companion)
    title = (companion / "README.md").read_text(encoding="utf-8").partition("\n")[0]
    for where, text in (("manifest", manifest.get("description")), ("catalog", entry.get("description")), ("README title", title)):
        if "experimental" not in str(text).lower():
            refuse("experimental-label", f"the {where} of the companion does not say experimental")
    return variant


def check_package(root: Path) -> str:
    """The variant of a build that keeps every rule which does not depend on the variant."""
    catalog = read_object(root / CATALOG, "package", plugins=list)
    if set(catalog) != {"name", "owner", "plugins"}:
        refuse("catalog", "it has other keys than name, owner and plugins, and such a key can move the plugins")
    entries = catalog["plugins"]
    for entry in entries:
        known_keys(entry, f"the entry {entry.get('name')} of the catalog")
    main, companion = root / "plugins" / MAIN, root / "plugins" / COMPANION
    names = [MAIN, *([COMPANION] if companion.exists() else [])]
    if [(entry.get("name"), entry.get("source")) for entry in entries] != [(name, f"./plugins/{name}") for name in names]:
        refuse("catalog", "its entries are not the plugins of the build, each with the source ./plugins/ and its name")
    if other := sorted(path.name for path in (root / "plugins").iterdir() if path.name not in names or path.is_symlink()):
        refuse("catalog", f"plugins/ has {', '.join(other)}, which is not a directory that the catalog names")
    if any(top(name) == "hooks" for name in check_files(main)):
        refuse("main-plugin-hooks", "the main plugin has hooks, and it never installs one")
    known_keys(read_object(main / MANIFEST, "package"), "the manifest of the main plugin")
    return check_companion(companion, entries[1]) if companion.exists() else "none"


def text_of(path: Path, code: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        refuse(code, f"{path.name} is missing or cannot be read")


def check_measurement(root: Path, work: Path | None, ledger: Path | None) -> None:
    """H1 and H2 only with a measurement that allows them, of these two plugins (sections 13 and 14 of the protocol)."""
    if work is None or ledger is None:
        refuse("measurement", "full needs --measurement and --ledger: without a measurement H1 and H2 are not registered")
    try:
        summary = execute(argparse.Namespace(action="summary", work=work, ledger=ledger))
    except Refused as refused:
        refuse(refused.code, refused.detail or "the summary command of the launcher refuses these files")
    except LedgerRefusal as error:
        refuse("ledger", error.code)
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError) as error:
        refuse("measurement", f"its files do not have the shape that the launcher writes: {type(error).__name__}")
    if summary["measurementAllowsRegistration"] is not True:
        refuse("measurement", "by the rules of the protocol, these results do not allow the registration of H1 and H2")
    for name in (MAIN, COMPANION):
        if tree_digest(root / "plugins" / name) != summary["plugins"].get(name):
            refuse("measured-build", f"{name} is not the measured one, so its figures are those of another build")


def check(args: argparse.Namespace, root: Path) -> dict:
    try:
        found = check_package(root)
    except (AttributeError, KeyError, TypeError, OSError, ValueError) as error:
        refuse("package", f"it does not have the shape of a build: {type(error).__name__}")
    if found != args.variant:
        refuse("variant", f"the build has the variant {found}, and {args.variant} is required")
    texts = [(args.pilot_docs / name, "pilot-guide") for name in PILOT_TEXTS]
    texts += [(args.release_notes, "release-notes")] if args.release_notes else []
    read = {path: text_of(path, code) for path, code in texts}
    if found == "none" and (named := [path.name for path, text in read.items() if OPTION in text]):
        refuse("pilot-guide", f"{', '.join(named)} names {OPTION}, and the catalog has no entry {COMPANION}")
    if found == "inbox" and not WHY.search(read.get(args.release_notes, "")):
        refuse("release-notes", "inbox needs --release-notes with a line that begins: No notice is sent because <the reason>")
    if found == "full":
        check_measurement(root, args.measurement, args.ledger)
    return {"status": "passed", "variant": found, "treeSha256": tree_digest(root), "notChecked": NOT_CHECKED}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("package", type=Path, metavar="BUILD", help="the directory of the build, or its .tar.gz archive")
    parser.add_argument("--variant", choices=VARIANTS, required=True, help="the variant that the release is meant to have")
    parser.add_argument("--measurement", type=Path, help="the work directory of the seeded measurement; needed for full")
    parser.add_argument("--ledger", type=Path, help="the session ledger of that measurement; needed for full")
    parser.add_argument("--release-notes", type=Path, help="the text of the release; needed for inbox")
    parser.add_argument("--pilot-docs", type=Path, default=ROOT / "docs/pilot", help="default: the ones of this checkout")
    args = parser.parse_args(argv)
    try:
        with opened(args.package) as root:
            print(json.dumps(check(args, root)))
        return 0
    except Refused as refused:
        print(json.dumps({"refused": refused.code, "detail": refused.detail}), file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
